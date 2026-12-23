#!/usr/bin/env python3
"""Botón de voz del mando -> micrófono -> Whisper local -> script de Home Assistant. Sin Google ni internet.

Pulsar el botón hace de «Ok Google». Los nombres que se pueden decir son los mismos scripts script.google_*
que usa el Nest Hub, y se leen de HA en cada orden. Solo se graba tras pulsar y el sonido no se guarda.
  mando_voz.py               escucha el botón (lo arranca el servicio)
  mando_voz.py --texto «x»   dice qué entendería, sin ejecutar nada
  mando_voz.py --wav f.wav   reconoce un wav (16 kHz, mono, 16 bits), sin ejecutar nada
"""
import array
import glob
import json
import os
import re
import select
import socket
import struct
import subprocess
import sys
import time
import unicodedata
import urllib.request
import wave
from difflib import SequenceMatcher

HASS_URL = os.environ.get("HASS_URL", "http://127.0.0.1:8123")
TOKEN = os.environ.get("HASS_TOKEN", "")
KODI = os.environ.get("KODI", "media_player.192_168_1_37")
WHISPER = (os.environ.get("WHISPER_HOST", "127.0.0.1"), int(os.environ.get("WHISPER_PORT", "10300")))
USB = os.environ.get("MANDO_USB", "")      # vid:pid; vacío = cualquier USB que tenga la tecla
TECLAS = {int(t) for t in os.environ.get("MANDO_TECLAS", "582,583,217").split(",")}
# Botón rojo (116 power): enciende la tele y la pone en doctrina. Kodi sigue recibiéndolo (para lo que suena)
TELE = {int(t) for t in os.environ.get("MANDO_TELE", "116").split(",") if t.strip()}
TELE_SCRIPT = os.environ.get("MANDO_TELE_SCRIPT", "script.google_tele")
MICRO = os.environ.get("MANDO_MICRO", "")  # fuente de PulseAudio; vacío = la del mismo USB que el botón
EV = struct.Struct("llHHi")
RITMO = 16000
MINIMO, MARGEN = 0.74, 0.08                # parecido mínimo y ventaja sobre el segundo
# Otras formas de decir lo mismo (nombre del script -> frases)
OTRAS = {"Cine": ["una peli", "una pelicula", "peliculas", "pelis", "quiero ver una peli", "quiero ver una pelicula"], "Series": ["una serie", "quiero ver una serie"],
         "Dibujos": ["los dibujos", "dibujos animados"], "Sorpresa": ["una sorpresa"], "Música": ["canciones"],
         "Favorito": ["favoritos", "añadelo a favoritos", "guardalo en favoritos"],
         "Cenando": ["estamos cenando", "la cena", "cenar"], "Tele": ["la tele", "television", "kodi"], "Cartelera": ["que hay", "que pelis hay"],
         "Up": ["ap", "op", "app", "ub", "ab", "la peli ap", "ponap", "ponab"], "El cuerpo humano": ["erase una vez el cuerpo humano"]}
RELLENO = {"ok", "okey", "google", "oye", "enciende", "pon", "ponme", "ponnos", "bon", "buen", "reproduce", "quiero", "queremos", "ver",
           "abre", "por", "favor", "porfa", "un", "una", "el", "la", "los", "las", "lo", "de", "del", "a", "en", "al",
           "peli", "pelicula", "serie", "y"}


def ha(ruta, datos=None):
    pet = urllib.request.Request(HASS_URL + "/api/" + ruta, None if datos is None else json.dumps(datos).encode(),
                                 {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    with urllib.request.urlopen(pet, timeout=10) as r:
        return json.load(r)


def aviso(texto, ms=4000):
    print(texto, flush=True)
    try:
        ha("services/kodi/call_method", {"entity_id": KODI, "method": "GUI.ShowNotification",
                                         "title": "Voz", "message": texto, "displaytime": ms})
    except Exception as e:
        print("No he podido avisar en Kodi:", type(e).__name__, flush=True)


def ordenes():
    """nombre -> script. Los que HA no tenga cargados no se ofrecen."""
    return {e["attributes"].get("friendly_name", e["entity_id"]): e["entity_id"] for e in ha("states")
            if e["entity_id"].startswith("script.google_") and e["state"] != "unavailable"}


# --- de lo oído a la orden ---

def palabras(t):
    t = unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", t)


def sonido(t):
    """Como suena en castellano, para que «bayana» y «vaiana» sean casi iguales."""
    t = " ".join(palabras(t))
    for a, b in (("ch", "X"), ("h", ""), ("v", "b"), ("ll", "y"), ("qu", "k"), ("ce", "ze"), ("ci", "zi"), ("c", "k"),
                 ("z", "s"), ("ge", "je"), ("gi", "ji"), ("w", "u")):
        t = t.replace(a, b)
    return re.sub(r"(.)\1", r"\1", re.sub(r"i(?=[aeou])", "y", t))


def sin_relleno(t):
    p = palabras(t)
    return " ".join(x for x in p if x not in RELLENO) or " ".join(p)


def parecido(a, b):
    sa, sb = sonido(a), sonido(b)
    return SequenceMatcher(None, sa, sb, autojunk=False).ratio() if sa and sb else 0


def elegir(texto, nombres):
    """(nombre, puntos, dudas). Ante la duda no elige: poner otra cosa es peor que pedir que repitan."""
    if not palabras(texto) or not nombres:
        return None, 0, []
    puntos = {}
    for n in nombres:
        frases = [n, *OTRAS.get(n, [])]
        puntos[n] = max(max(parecido(texto, f), parecido(sin_relleno(texto), sin_relleno(f))) for f in frases)
    orden = sorted(puntos, key=puntos.get, reverse=True)
    mejor = puntos[orden[0]]
    dudas = [n for n in orden[1:] if mejor - puntos[n] < MARGEN]
    if mejor < MINIMO:
        return None, mejor, []
    return (None, mejor, [orden[0], *dudas]) if dudas else (orden[0], mejor, [])


# --- reconocedor (protocolo Wyoming) ---

def manda(s, tipo, datos=None, carga=b""):
    cab = {"type": tipo, "data": datos or {}}
    if carga:
        cab["payload_length"] = len(carga)
    s.sendall(json.dumps(cab).encode() + b"\n" + carga)


def recibe(f):
    linea = f.readline()
    if not linea:
        raise ConnectionError("el reconocedor ha cerrado")
    cab = json.loads(linea)
    datos = cab.get("data") or {}
    if cab.get("data_length"):
        datos.update(json.loads(f.read(cab["data_length"])))
    if cab.get("payload_length"):
        f.read(cab["payload_length"])
    return cab["type"], datos


def reconoce(pcm):
    formato = {"rate": RITMO, "width": 2, "channels": 1}
    with socket.create_connection(WHISPER, timeout=20) as s, s.makefile("rb") as f:
        manda(s, "transcribe", {"language": "es"})
        manda(s, "audio-start", formato)
        for i in range(0, len(pcm), 8192):
            manda(s, "audio-chunk", formato, pcm[i:i + 8192])
        manda(s, "audio-stop")
        while True:
            tipo, datos = recibe(f)
            if tipo == "transcript":
                return datos.get("text", "").strip()
            if tipo == "error":
                raise RuntimeError(datos.get("text", "error del reconocedor"))


# --- micrófono y botón ---

def raiz_usb(evento):
    d = os.path.realpath("/sys/class/input/" + evento)
    while d != "/":
        if os.path.exists(d + "/idVendor"):
            return d
        d = os.path.dirname(d)


def fuente(evento):
    """Fuente de PulseAudio del mismo aparato USB que el botón; nunca otro micrófono de la casa."""
    if MICRO:
        return MICRO
    tarjetas = {os.path.basename(c)[4:] for c in glob.glob((raiz_usb(evento) or "/nada") + "/*/sound/card*")}
    lista = json.loads(subprocess.run(["pactl", "-f", "json", "list", "sources"], capture_output=True, text=True,
                                      check=True, timeout=5, env={**os.environ, "LC_ALL": "C"}).stdout)
    for s in lista:
        p = s.get("properties", {})
        if p.get("alsa.card") in tarjetas and p.get("device.class") != "monitor":
            return s["name"]


def volumen(pcm):
    m = array.array("h", pcm[:len(pcm) // 2 * 2])
    return (sum(x * x for x in m) / len(m)) ** 0.5 if m else 0


def graba(cmd, fd_boton, maximo=7.0):
    """Graba hasta soltar el botón (si se mantiene) o hasta que hay silencio tras hablar (si fue un toque)."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    ini, fin, pcm, ruido, hablado, callado, pulsado = time.monotonic(), None, bytearray(), None, False, 0.0, True
    trozo = RITMO // 10 * 2
    try:
        while (ahora := time.monotonic()) - ini < maximo and (fin is None or ahora < fin):
            listos = select.select([p.stdout, *([fd_boton] if fd_boton is not None else [])], [], [], 0.2)[0]
            if fd_boton is not None and fd_boton in listos:
                for _, _, tipo, code, valor in EV.iter_unpack(os.read(fd_boton, EV.size * 64)):
                    if tipo == 1 and code in TECLAS and valor == 0:
                        pulsado = False
                        if time.monotonic() - ini > 0.8 and fin is None:
                            fin = time.monotonic() + 0.3
            if p.stdout in listos:
                b = os.read(p.stdout.fileno(), trozo)
                if not b:
                    break
                pcm += b
                v, seg = volumen(b), len(b) / (RITMO * 2)
                ruido = v if ruido is None else min(ruido * 1.02, max(v, 1))
                if v > max(250, ruido * 3):
                    hablado, callado = True, 0.0
                else:
                    callado += seg
                if not pulsado and fin is None and callado > (1.0 if hablado else 3.5):
                    break
    finally:
        p.terminate()
        p.wait()
    return bytes(pcm) if hablado else b""  # con silencio, Whisper se inventa palabras


def atiende(evento, fd):
    micro = fuente(evento)
    if not micro:
        return aviso("El mando no tiene micrófono que vea este equipo")
    aviso("Te escucho…", 2500)
    pcm = graba(["parec", "--raw", f"--device={micro}", f"--rate={RITMO}", "--format=s16le", "--channels=1",
                 "--latency-msec=50"], fd)
    if len(pcm) < RITMO:  # nadie ha hablado, o menos de medio segundo
        return aviso("No he oído nada")
    texto = reconoce(pcm)
    if not texto:
        return aviso("No he oído nada")
    lista = ordenes()
    nombre, _, dudas = elegir(texto, lista)
    if dudas:
        return aviso("¿" + " o ".join(dudas[:3]) + "?", 6000)
    if not nombre:
        return aviso(f"No sé qué es «{texto}»")
    ident = lista[nombre]
    # La cartelera hablada usa la voz de Google por el Nest Hub: con el mando se enseña la lista en la tele
    if ident == "script.google_cartelera" and "Dibujos" in lista:
        ident = lista["Dibujos"]
    aviso(f"{nombre}  (he oído «{texto}»)")
    ha("services/script/turn_on", {"entity_id": ident})


def tiene_tecla(evento):
    try:
        bits = open(f"/sys/class/input/{evento}/device/capabilities/key").read().split()
        ids = ":".join(open(f"/sys/class/input/{evento}/device/id/{x}").read().strip() for x in ("vendor", "product"))
    except OSError:
        return False
    if USB and ids.lower() != USB.lower():
        return False
    mapa = sum(int(b, 16) << (64 * i) for i, b in enumerate(reversed(bits)))
    return raiz_usb(evento) is not None and any(mapa >> t & 1 for t in TECLAS | TELE)


def vacia(fd):
    """Tira lo pulsado mientras atendía, para no encadenar órdenes."""
    try:
        while os.read(fd, EV.size * 64):
            pass
    except BlockingIOError:
        pass


def escucha():
    abiertos, avisado = {}, None
    while True:
        for e in (os.path.basename(x) for x in glob.glob("/sys/class/input/event*")):
            if e not in abiertos.values() and tiene_tecla(e):
                try:
                    abiertos[os.open("/dev/input/" + e, os.O_RDONLY | os.O_NONBLOCK)] = e
                except OSError as err:
                    print(e, err, flush=True)
        if avisado != sorted(abiertos.values()):
            avisado = sorted(abiertos.values())
            print("Escuchando el botón en:", avisado or "nada (¿receptor sin enchufar?)", flush=True)
        for fd in select.select(list(abiertos), [], [], 5)[0]:
            try:
                datos = os.read(fd, EV.size * 64)
                if any(t == 1 and c in TELE and v == 1 for _, _, t, c, v in EV.iter_unpack(datos)):
                    try:
                        ha("services/script/turn_on", {"entity_id": TELE_SCRIPT})
                        print("Botón rojo:", TELE_SCRIPT, flush=True)
                    except Exception as err:
                        print("Botón rojo:", type(err).__name__, err, flush=True)
                elif any(t == 1 and c in TECLAS and v == 1 for _, _, t, c, v in EV.iter_unpack(datos)):
                    try:
                        atiende(abiertos[fd], fd)
                    except Exception as err:
                        print(type(err).__name__, err, flush=True)
                        aviso("La voz no funciona ahora")
                    vacia(fd)
            except BlockingIOError:
                pass
            except OSError:
                os.close(fd)
                del abiertos[fd]


def main():
    if len(sys.argv) == 3 and sys.argv[1] in ("--texto", "--wav"):
        texto = sys.argv[2]
        if sys.argv[1] == "--wav":
            with wave.open(texto) as w:
                assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RITMO, 1, 2), "16 kHz, mono, 16 bits"
                texto = reconoce(w.readframes(w.getnframes()))
        print(f"He oído «{texto}» ->", *elegir(texto, ordenes()))
    else:
        escucha()


if __name__ == "__main__":
    main()
