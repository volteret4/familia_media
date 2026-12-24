"""Órdenes: cine, series, favorito, guardar_favorito, dibujos, sorpresa, musica, pelicula (ruta), serie (ruta), camara,
adulto (ruta: una peli de /mnt/NFS/pelis/, del selector del panel «Tele» de HA).

Home Assistant lo llama con Addons.ExecuteAddon y params {"orden": ..., "ruta": ...}.
cine, series, favorito y adulto necesitan Adultos: si está Familia, piden el PIN. El resto solo reproduce
contenido de Enanos: las rutas de fuera se rechazan aquí. El perfil nunca cambia solo.
"""
import os
import random
import sys
import time
import uuid
from urllib.parse import unquote

import xbmc
import xbmcgui
from comun import DATOS, aviso, ruta_adultos, capitulos, ejecutar_adultos, guardar_favorito, guardar_pendiente, perfil, rpc

ENANOS = "/mnt/NFS/Enanos/"
ALEATORIO = "plugin://plugin.audio.subsonic/?action=list_tracks&menu_id=tracks_random"


def demasiadas():
    """Freno para «enciende todo»: si llegan varias órdenes a la vez, no se ejecuta ninguna."""
    carpeta = os.path.join(DATOS, "ordenes")
    os.makedirs(carpeta, exist_ok=True)
    with open(os.path.join(carpeta, uuid.uuid4().hex), "w"):
        pass
    xbmc.sleep(1500)
    recientes = 0
    for n in os.listdir(carpeta):
        r = os.path.join(carpeta, n)
        try:
            edad = time.time() - os.path.getmtime(r)
            if edad < 4:
                recientes += 1
            elif edad > 30:
                os.remove(r)
        except OSError:
            pass
    return recientes > 1


def pelis():
    r = rpc("VideoLibrary.GetMovies", properties=["file", "art"], sort={"method": "sorttitle"},
            filter={"field": "path", "operator": "startswith", "value": ENANOS})
    return r.get("movies", [])


def series():
    r = rpc("VideoLibrary.GetTVShows", properties=["file", "art"], sort={"method": "sorttitle"},
            filter={"field": "path", "operator": "startswith", "value": ENANOS})
    return r.get("tvshows", [])


def reproducir(ruta):
    rpc("Player.Open", item={"file": ruta})


def siguiente(ruta):
    eps = capitulos(ruta)
    if not eps:
        return aviso("No encuentro capítulos")
    e = next((e for e in eps if not e["playcount"]), eps[0])
    rpc("Player.Open", item={"episodeid": e["episodeid"]})


def dibujos():
    cosas = [(p, reproducir) for p in pelis()] + [(s, siguiente) for s in series()]
    if not cosas:
        return aviso("No hay nada en Enanos")
    filas = []
    for c, _ in cosas:
        f = xbmcgui.ListItem(c["label"])
        f.setArt({"icon": c.get("art", {}).get("poster", "")})
        filas.append(f)
    n = xbmcgui.Dialog().select("Dibujos", filas, useDetails=True)
    if n >= 0:
        cosa, accion = cosas[n]
        accion(cosa["file"])


def musica():
    canciones = [f["file"] for f in rpc("Files.GetDirectory", directory=ALEATORIO, media="music").get("files", [])
                 if f.get("filetype") == "file"]
    if not canciones:
        return aviso("No hay conexión con la música")
    rpc("Playlist.Clear", playlistid=0)
    for c in canciones:
        rpc("Playlist.Add", playlistid=0, item={"file": c})
    rpc("Player.Open", item={"playlistid": 0, "position": 0})


def main():
    params = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    orden, ruta = params.get("orden", ""), unquote(params.get("ruta", ""))
    if orden == "camara":  # sin el freno ni CEC: tiene que salir ya y no cambiar nada de lo que se ve
        from camara import camara
        return camara()
    if demasiadas():
        return
    xbmc.executebuiltin("CECActivateSource")  # enciende la tele si hay adaptador CEC
    if orden == "adulto" and not ruta_adultos(ruta):
        return aviso("Eso no se puede pedir desde aquí")
    if orden in ("cine", "series", "favorito", "adulto"):
        if perfil() == "Adultos":
            ejecutar_adultos(orden, ruta)
        else:
            guardar_pendiente(orden, ruta)
            xbmc.executebuiltin("LoadProfile(Adultos,prompt)")
    elif orden == "guardar_favorito":
        guardar_favorito()
    elif orden == "dibujos":
        dibujos()
    elif orden == "sorpresa":
        p = pelis()
        reproducir(random.choice(p)["file"]) if p else aviso("No hay pelis en Enanos")
    elif orden == "musica":
        musica()
    elif orden in ("pelicula", "serie"):
        if not ruta.startswith(ENANOS) or ".." in ruta:
            return aviso("Eso no se puede pedir por voz")
        (reproducir if orden == "pelicula" else siguiente)(ruta)
    else:
        aviso(f"No conozco la orden «{orden}»")


main()
