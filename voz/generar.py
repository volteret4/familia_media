#!/usr/bin/env python3
"""generar.py [carpeta Enanos [carpeta de pelis de Adultos]] > familia_voz.yaml: scripts de Home Assistant.

Las órdenes fijas más un script por peli y serie de Enanos. El nombre (alias) es lo que se dice:
«Ok Google, enciende <nombre>». Los nombres se cambian en nombres.json.
Además un script.adultos_* por peli de Adultos (/mnt/NFS/pelis) para el selector del panel «Tele»: no empiezan
por google_, así que ni el puente Matter ni la voz del mando los ven. Kodi pide el PIN si está Familia.
"""
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import quote

KODI = "media_player.192_168_1_37"
ALTAVOZ = "media_player.cuarto_de_estar"
TTS = "tts.google_translate_en_com"
NEST = "media_player.cuarto_de_estar"  # el Nest Hub
CAMARA = "camera.garaje_fluido"  # Reolink del garaje (flujo pequeño: arranca antes)
TELE = "script.google_tele"  # tele/familia_tele.yaml: pone la tele en la entrada de doctrina
VIDEO = {".mkv", ".mp4", ".avi", ".m4v", ".ts"}
ORDENES = [("Cine", "cine"), ("Series", "series"), ("Dibujos", "dibujos"), ("Sorpresa", "sorpresa"), ("Música", "musica"),
           ("Favorito", "guardar_favorito"), ("Cenando", "favorito"), ("Cámara", "camara")]
NOMBRES = json.loads((Path(__file__).resolve().parent / "nombres.json").read_text())


def slug(t):
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")


def limpio(nombre):
    return re.split(r"[(\[]", nombre)[0].strip(" .-_")


def pelis_de(carpeta, orden="pelicula"):
    pelis = []
    for p in sorted(carpeta.iterdir()):
        videos = [p] if p.is_file() else sorted(p.rglob("*"), key=lambda v: -v.stat().st_size)
        videos = [v for v in videos if v.is_file() and v.suffix.lower() in VIDEO]
        if videos:
            base = p.stem if p.is_file() else p.name
            anio = re.search(r"\((\d{4})\)", base)
            pelis.append((limpio(base), anio.group(1) if anio else "", orden, str(videos[0])))
    return pelis


def con_anio_si_repe(cosas):
    repes = Counter(t for t, *_ in cosas)
    for t, anio, orden, ruta in cosas:
        nombre = NOMBRES.get(t, t)
        yield (f"{nombre} {anio}".strip() if repes[t] > 1 else nombre), orden, ruta


def titulos(raiz):
    pelis = pelis_de(raiz / "pelis")
    series = [(limpio(s.name), "", "serie", f"{s}/") for s in sorted((raiz / "series").iterdir()) if s.is_dir()]
    yield from con_anio_si_repe(pelis + series)


def script(alias, orden, ruta=None):
    params = {"orden": orden}
    if ruta:
        params["ruta"] = quote(ruta, safe="/")  # comas, paréntesis y = romperían los parámetros de Kodi
    pasos = [{"action": "kodi.call_method", "target": {"entity_id": KODI},
              "data": {"method": "Addons.ExecuteAddon", "addonid": "script.familia.voz", "params": params, "wait": False}}]
    if orden not in ("guardar_favorito", "camara"):  # lo que pone algo en Kodi pone la tele en Kodi (a la vez); la cámara es un recuadro encima de lo que se vea
        pasos.append({"action": "script.turn_on", "target": {"entity_id": TELE}})
    return {"alias": alias, "mode": "single", "sequence": pasos}  # sequence[0] es Kodi: lo lee instalar_voz.sh


def main():
    raiz = Path(sys.argv[1] if len(sys.argv) > 1 else "/mnt/NFS/Enanos")
    adultos = Path(sys.argv[2] if len(sys.argv) > 2 else "/mnt/NFS/pelis")
    lista = list(titulos(raiz))
    if not lista:
        sys.exit(f"No hay títulos en {raiz}")
    salida = {}
    def anade(alias, cuerpo, prefijo="google_"):
        ident = base = prefijo + slug(alias)
        n = 2
        while ident in salida:
            ident, n = f"{base}_{n}", n + 1
        salida[ident] = cuerpo
    for alias, orden in ORDENES:
        anade(alias, script(alias, orden))
    anade("Cartelera", {"alias": "Cartelera", "mode": "single", "sequence": [{
        "action": "tts.speak", "target": {"entity_id": TTS},
        "data": {"media_player_entity_id": ALTAVOZ, "language": "es", "cache": True,
                 "message": "En dibujos hay: " + ", ".join(n for n, *_ in lista) + ". Di enciende, y el título."}}]})
    anade("Garaje", {"alias": "Garaje", "mode": "single", "sequence": [{  # la cámara en el Nest Hub
        "action": "camera.play_stream", "target": {"entity_id": CAMARA}, "data": {"media_player": NEST}}]})
    for nombre, orden, ruta in lista:
        anade(nombre, script(nombre, orden, ruta))
    if adultos.is_dir():
        vistos = set()
        for nombre, orden, ruta in con_anio_si_repe(pelis_de(adultos, "adulto")):
            if nombre not in vistos:  # dos copias de la misma peli (mismo título y año): basta una
                vistos.add(nombre)
                anade(nombre, script(nombre, orden, ruta), "adultos_")
    print("# Generado por familia_media/voz/generar.py: no lo edites a mano")
    print(json.dumps(salida, ensure_ascii=False, indent=2))  # JSON es YAML válido


main()
