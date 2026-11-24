import json
import os
import time

import xbmc
import xbmcgui
import xbmcvfs

# Estado común a los dos perfiles
DATOS = xbmcvfs.translatePath("special://masterprofile/addon_data/script.familia.voz/")
PENDIENTE = os.path.join(DATOS, "pendiente.json")
FAVORITO = os.path.join(DATOS, "favorito.json")
LISTAS = {"cine": "pelis", "series": "series"}


def rpc(metodo, **params):
    r = json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params})))
    return r.get("result", {})


def perfil():
    return rpc("Profiles.GetCurrentProfile").get("label", "")


def aviso(texto):
    xbmcgui.Dialog().notification("Kodi", texto, xbmcgui.NOTIFICATION_INFO, 5000)


def capitulos(ruta):
    eps = rpc("VideoLibrary.GetEpisodes", properties=["season", "episode", "playcount", "file"],
              filter={"field": "path", "operator": "startswith", "value": ruta}).get("episodes", [])
    return sorted(eps, key=lambda e: (e["season"] == 0, e["season"], e["episode"]))  # especiales al final


def guardar_favorito():
    """Apunta lo que se está viendo. Solo en Adultos, para que los niños no pisen el de los mayores."""
    if perfil() != "Adultos":
        return aviso("Los favoritos se guardan desde Adultos")
    if not any(p["playerid"] == 1 for p in rpc("Player.GetActivePlayers") or []):
        return aviso("No se está viendo nada")
    item = rpc("Player.GetItem", playerid=1, properties=["file", "title"]).get("item", {})
    ruta = item.get("file", "")
    if not ruta.startswith("/mnt/NFS/"):
        return aviso("Solo se pueden guardar pelis y series")
    os.makedirs(DATOS, exist_ok=True)
    with open(FAVORITO + ".tmp", "w") as f:
        json.dump({"ruta": ruta, "tipo": item.get("type")}, f)
    os.replace(FAVORITO + ".tmp", FAVORITO)
    aviso("Guardado: " + (item.get("title") or item.get("label") or os.path.basename(ruta)))


def abrir_favorito():
    """Sigue el favorito por donde iba; si era un capítulo ya visto, pone el siguiente de la serie."""
    try:
        with open(FAVORITO) as f:
            fav = json.load(f)
    except (OSError, ValueError):
        return aviso("Todavía no hay ningún favorito")
    ruta = fav["ruta"]
    if fav.get("tipo") == "episode":
        eps = capitulos(os.path.dirname(ruta) + "/")
        n = next((i for i, e in enumerate(eps) if e["file"] == ruta), None)
        if n is not None and eps[n]["playcount"]:
            ruta = next((e["file"] for e in eps[n + 1:] if not e["playcount"]), ruta)
    if not os.path.exists(ruta):
        return aviso("El favorito ya no está en el disco")
    rpc("Player.Open", item={"file": ruta}, options={"resume": True})


def ejecutar_adultos(orden):
    abrir_favorito() if orden == "favorito" else abrir_lista(orden)


def abrir_lista(orden):
    xbmc.executebuiltin(f"ActivateWindow(Videos,special://profile/playlists/video/{LISTAS[orden]}.xsp,return)")


def guardar_pendiente(orden):
    os.makedirs(DATOS, exist_ok=True)
    with open(PENDIENTE, "w") as f:
        json.dump({"orden": orden, "hora": time.time()}, f)


def sacar_pendiente():
    """Orden que esperaba al PIN, si es reciente."""
    try:
        with open(PENDIENTE) as f:
            p = json.load(f)
        os.remove(PENDIENTE)
        return p["orden"] if time.time() - p["hora"] < 180 else None
    except (OSError, ValueError, KeyError):
        return None
