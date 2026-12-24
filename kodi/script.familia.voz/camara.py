"""Cámara del garaje (Reolink): recuadro pequeño en una esquina, encima de lo que se esté viendo, que no se corta.

OK con el recuadro abierto: la cámara a pantalla completa con sonido; lo que se veía se para y se apunta por dónde iba.
Atrás, Stop o salir de la pantalla completa: se cierra la cámara y sigue lo de antes donde iba.
Sin tocar nada, el recuadro se quita solo a los SEGUNDOS segundos.
Las direcciones RTSP (llevan la contraseña) están en camara.json; lo escribe camara/instalar_camara.sh.
"""
import json
import os
import shutil
import ssl
import subprocess
import threading
import time
import urllib.request

import xbmc
import xbmcgui
from comun import DATOS, aviso, rpc

CONF = os.path.join(DATOS, "camara.json")
FOTOS = "/dev/shm/familia_camara"
SEGUNDOS = 30
MAX_COMPLETA = 15 * 60  # la pantalla completa tampoco se queda puesta para siempre
ABIERTA = "familia_camara"  # propiedad de la ventana Home: evita abrir dos a la vez
OK = {7, 100}  # seleccionar, clic
CERRAR = {9, 10, 13, 92}  # atrás, menú anterior, stop, atrás
PAUSA = {12, 79}  # pausa / reproducir: se pasan al vídeo de debajo
ANCHO, ALTO, MARGEN = 400, 300, 24  # en coordenadas de 1280x720


class Fotos(threading.Thread):
    """ffmpeg saca fotogramas del flujo pequeño; se guardan alternando nombres para que Kodi no use su caché."""

    def __init__(self, url, foto):
        super().__init__(daemon=True)
        os.makedirs(FOTOS, exist_ok=True)
        self.ultima, self.n, self.fin, self.foto = None, 0, False, foto
        self.ff = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-rtsp_transport", "tcp", "-i", url,
                                    "-an", "-vf", "fps=5", "-q:v", "5", "-f", "image2pipe", "-c:v", "mjpeg", "-"],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def run(self):
        threading.Thread(target=self.primera, daemon=True).start()
        resto = b""
        while not self.fin:
            trozo = self.ff.stdout.read1(65536) if hasattr(self.ff.stdout, "read1") else self.ff.stdout.read(65536)
            if not trozo:
                break
            resto += trozo
            while True:
                fin = resto.find(b"\xff\xd9")
                if fin < 0:
                    break
                foto, resto = resto[:fin + 2], resto[fin + 2:]
                ini = foto.find(b"\xff\xd8")
                if ini >= 0:
                    ruta = os.path.join(FOTOS, f"f{self.n % 3}.jpg")
                    try:
                        with open(ruta, "wb") as f:
                            f.write(foto[ini:])
                    except OSError:
                        return
                    self.n += 1
                    self.ultima = ruta

    def primera(self):
        """El flujo tarda unos 5 s en dar el primer fotograma: mientras, una foto suelta (tarda medio segundo)."""
        try:
            sin_cert = ssl._create_unverified_context()  # la cámara usa un certificado propio
            datos = urllib.request.urlopen(self.foto, timeout=5, context=sin_cert).read()
        except OSError:
            return
        if datos.startswith(b"\xff\xd8") and self.n == 0:
            ruta = os.path.join(FOTOS, "inicio.jpg")
            try:
                with open(ruta, "wb") as f:
                    f.write(datos)
            except OSError:  # ya se ha cerrado
                return
            if self.n == 0:
                self.ultima = ruta

    def parar(self):
        self.fin = True
        self.ff.kill()
        self.ff.wait()
        shutil.rmtree(FOTOS, ignore_errors=True)


class Recuadro(xbmcgui.WindowDialog):
    def __init__(self):
        super().__init__()
        x, y = 1280 - ANCHO - MARGEN, MARGEN
        self.imagen = xbmcgui.ControlImage(x, y, ANCHO, ALTO, "", aspectRatio=1)
        self.rotulo = xbmcgui.ControlLabel(x + 10, y + ALTO - 34, ANCHO - 20, 30, "[B]Garaje · OK: pantalla completa[/B]",
                                           font="font12", textColor="FFFFFFFF")
        self.addControls([self.imagen, self.rotulo])
        self.respuesta = None

    def onAction(self, accion):
        a = accion.getId()
        if a in OK:
            self.respuesta = "completa"
            self.close()
        elif a in CERRAR:
            self.respuesta = "cerrar"
            self.close()
        elif a in PAUSA:
            xbmc.Player().pause()


def antes():
    """Lo que se está viendo o escuchando, para seguirlo luego por donde iba."""
    for p in rpc("Player.GetActivePlayers") or []:
        if p["playerid"] in (0, 1):
            item = rpc("Player.GetItem", playerid=p["playerid"], properties=["file"]).get("item", {})
            prop = rpc("Player.GetProperties", playerid=p["playerid"], properties=["time", "position", "playlistid"])
            return {"playerid": p["playerid"], "file": item.get("file", ""), "tiempo": prop.get("time"),
                    "playlist": prop.get("playlistid", -1), "posicion": prop.get("position", -1)}
    return None


def seguir(previo):
    if not previo:
        return
    t = previo["tiempo"] or {}
    if previo["playerid"] == 0 and previo["playlist"] == 0 and previo["posicion"] >= 0:  # música en lista
        rpc("Player.Open", item={"playlistid": 0, "position": previo["posicion"]})
    elif previo["file"]:
        rpc("Player.Open", item={"file": previo["file"]})
    else:
        return
    if t:
        for _ in range(40):  # Player.Seek solo vale cuando ya está sonando
            xbmc.sleep(250)
            if xbmc.Player().isPlaying() and xbmc.Player().getTime() > 0:
                break
        rpc("Player.Seek", playerid=previo["playerid"],
            value={"time": {k: t.get(k, 0) for k in ("hours", "minutes", "seconds", "milliseconds")}})


def completa(url):
    previo = antes()
    xbmc.Player().stop()
    xbmc.sleep(500)
    item = xbmcgui.ListItem("Garaje")
    item.getVideoInfoTag().setTitle("Garaje")
    xbmc.Player().play(url, item)
    monitor, inicio, visto, fuera = xbmc.Monitor(), time.time(), False, 0
    while not monitor.abortRequested() and time.time() - inicio < MAX_COMPLETA:
        xbmc.sleep(500)  # xbmc.sleep atiende también los avisos de Kodi a este script
        if monitor.abortRequested():
            return
        sonando = xbmc.Player().isPlayingVideo() and xbmc.Player().getPlayingFile() == url
        if sonando and xbmc.getCondVisibility("Window.IsActive(fullscreenvideo)"):
            visto, fuera = True, 0
        elif visto:
            fuera += 1
            if fuera >= 4 or not sonando:  # 2 s fuera de pantalla completa (un cambio de modo de la tele dura menos)
                break
        elif time.time() - inicio > 20:  # no llegó a arrancar
            break
    if xbmc.Player().isPlaying() and xbmc.Player().getPlayingFile() == url:
        xbmc.Player().stop()
        xbmc.sleep(500)
    seguir(previo)


def camara():
    casa = xbmcgui.Window(10000)
    if casa.getProperty(ABIERTA):
        return
    try:
        with open(CONF) as f:
            conf = json.load(f)
    except (OSError, ValueError):
        return aviso("Falta configurar la cámara")
    casa.setProperty(ABIERTA, "1")
    fotos = Fotos(conf["pequeno"], conf["foto"])
    try:
        fotos.start()
        recuadro = Recuadro()
        recuadro.show()
        monitor, inicio, puesta = xbmc.Monitor(), time.time(), None
        while recuadro.respuesta is None and time.time() - inicio < SEGUNDOS:
            xbmc.sleep(200)  # aquí llegan las pulsaciones (onAction)
            if monitor.abortRequested():
                break
            if fotos.ultima and fotos.ultima != puesta:
                puesta = fotos.ultima
                recuadro.imagen.setImage(puesta, False)
            elif not fotos.ultima and time.time() - inicio > 12:
                aviso("La cámara no responde")
                break
        respuesta = recuadro.respuesta
        recuadro.close()
        del recuadro
        fotos.parar()
        if respuesta == "completa":
            completa(conf["principal"])
    finally:
        fotos.parar()
        casa.clearProperty(ABIERTA)
