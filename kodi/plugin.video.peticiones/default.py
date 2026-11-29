"""Pedir una peli: catálogo de TMDB; las peticiones llegan por Telegram.

Lee special://masterprofile/addon_data/plugin.video.peticiones/config.json, que escribe el deploy:
  {"tmdb": clave v3 o token v4, "telegram_token": ..., "telegram_chat": ..., "equipo": "doctrina"}
En el perfil «Familia» solo salen pelis infantiles y solo se ven sus propias peticiones.
Las peticiones se guardan en pedidas.json, en la misma carpeta, para todos los perfiles.
"""
import json
import os
import sys
import time
import unicodedata
from urllib.error import URLError
from urllib.parse import parse_qsl, urlencode
from urllib.request import Request, urlopen

import xbmc
import xbmcgui
import xbmcplugin
import xbmcvfs

BASE, HANDLE = sys.argv[0], int(sys.argv[1])
ARGS = dict(parse_qsl(sys.argv[2].lstrip("?")))
DATOS = xbmcvfs.translatePath("special://masterprofile/addon_data/plugin.video.peticiones/")
PEDIDAS = os.path.join(DATOS, "pedidas.json")
TMDB = "https://api.themoviedb.org/3"
IMG = "https://image.tmdb.org/t/p/"
INFANTIL = {16, 10751}  # Animación, Familia
FILTRO_INFANTIL = {"with_genres": "16|10751", "certification_country": "US", "certification.lte": "PG",
                   "include_adult": "false"}
LISTAS = {
    "populares": ("Populares", "/movie/popular", {"region": "ES"}),
    "cines": ("En cines", "/movie/now_playing", {"region": "ES"}),
    "pronto": ("Próximamente", "/movie/upcoming", {"region": "ES"}),
    "valoradas": ("Mejor valoradas", "/movie/top_rated", {}),
    "infantil": ("Infantiles populares", "/discover/movie", dict(FILTRO_INFANTIL, sort_by="popularity.desc")),
    "infantil_nuevas": ("Infantiles nuevas", "/discover/movie",
                        dict(FILTRO_INFANTIL, sort_by="primary_release_date.desc", **{"vote_count.gte": "20"})),
}
MENU_ADULTOS = ["populares", "cines", "pronto", "valoradas", "infantil"]
MENU_FAMILIA = ["infantil", "infantil_nuevas"]


def leer_json(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


CONFIG = leer_json(os.path.join(DATOS, "config.json"), {})


def rpc(metodo, **params):
    r = json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params})))
    return r.get("result", {})


def es_familia():
    return rpc("Profiles.GetCurrentProfile").get("label", "") == "Familia"


def aviso(texto):
    xbmcgui.Dialog().notification("Pedir una peli", texto, xbmcgui.NOTIFICATION_INFO, 5000)


def url(**params):
    return BASE + "?" + urlencode(params)


def tmdb(ruta, **params):
    clave = CONFIG.get("tmdb", "")
    cabeceras = {"Accept": "application/json", "User-Agent": "kodi-peticiones"}
    if len(clave) > 40:  # token de lectura v4
        cabeceras["Authorization"] = "Bearer " + clave
    else:
        params["api_key"] = clave
    params.setdefault("language", "es-ES")
    with urlopen(Request(f"{TMDB}{ruta}?{urlencode(params)}", headers=cabeceras), timeout=15) as r:
        return json.load(r)


def normal(texto):
    texto = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return "".join(c for c in texto if c.isalnum())


def biblioteca():
    """Lo que ya hay en Kodi (del perfil actual), por id de TMDB y por título + año."""
    por_id, por_titulo = {}, {}
    for p in rpc("VideoLibrary.GetMovies", properties=["uniqueid", "title", "originaltitle", "year", "file"]).get("movies", []):
        tmdb_id = (p.get("uniqueid") or {}).get("tmdb")
        if tmdb_id:
            por_id[str(tmdb_id)] = p
        for t in (p.get("title"), p.get("originaltitle")):
            if t:
                por_titulo[(normal(t), p.get("year"))] = p
    return por_id, por_titulo


def en_biblioteca(peli, bib):
    por_id, por_titulo = bib
    año = int((peli.get("release_date") or "0")[:4] or 0)
    return (por_id.get(str(peli["id"])) or por_titulo.get((normal(peli.get("title")), año))
            or por_titulo.get((normal(peli.get("original_title")), año)))


def carpeta(etiqueta, destino, icono="DefaultMovies.png"):
    li = xbmcgui.ListItem(etiqueta)
    li.setArt({"icon": icono, "thumb": icono})
    xbmcplugin.addDirectoryItem(HANDLE, destino, li, isFolder=True)


def raiz():
    familia = es_familia()
    for clave in MENU_FAMILIA if familia else MENU_ADULTOS:
        carpeta(LISTAS[clave][0], url(modo="lista", lista=clave))
    carpeta("Buscar", url(modo="buscar"), "DefaultAddonsSearch.png")
    carpeta("Lo que hemos pedido", url(modo="pedidas"), "DefaultPlaylist.png")
    xbmcplugin.endOfDirectory(HANDLE)


def item_peli(peli, bib, pedidas):
    año = (peli.get("release_date") or "")[:4]
    etiqueta = peli.get("title") or peli.get("original_title") or "?"
    if año:
        etiqueta += f" ({año})"
    if en_biblioteca(peli, bib):
        etiqueta += "  [COLOR lime]La tenemos[/COLOR]"
    elif str(peli["id"]) in pedidas:
        etiqueta += "  [COLOR yellow]Pedida[/COLOR]"
    li = xbmcgui.ListItem(etiqueta)
    arte = {}
    if peli.get("poster_path"):
        arte.update(poster=IMG + "w500" + peli["poster_path"], thumb=IMG + "w342" + peli["poster_path"])
    if peli.get("backdrop_path"):
        arte["fanart"] = IMG + "w1280" + peli["backdrop_path"]
    li.setArt(arte)
    info = li.getVideoInfoTag()
    info.setMediaType("movie")
    info.setTitle(peli.get("title") or "")
    info.setOriginalTitle(peli.get("original_title") or "")
    info.setPlot(peli.get("overview") or "")
    if año:
        info.setYear(int(año))
    if peli.get("vote_average"):
        info.setRating(float(peli["vote_average"]), int(peli.get("vote_count") or 0), "tmdb", True)
    li.setProperty("IsPlayable", "false")
    return li


def listar(resultados, mas=None):
    familia = es_familia()
    bib, pedidas = biblioteca(), leer_json(PEDIDAS, {})
    xbmcplugin.setContent(HANDLE, "movies")
    for peli in resultados:
        if familia and not INFANTIL & set(peli.get("genre_ids") or []):
            continue
        if peli.get("adult"):
            continue
        destino = url(modo="pedir", id=peli["id"])
        xbmcplugin.addDirectoryItem(HANDLE, destino, item_peli(peli, bib, pedidas), isFolder=False)
    if mas:
        carpeta("Más…", mas, "DefaultFolder.png")
        # El widget de la Pi enseña una lista suelta: desde aquí se llega a buscar y al resto
        carpeta("Buscar y otras listas", BASE, "DefaultAddonsSearch.png")
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def lista():
    clave, pagina = ARGS.get("lista", "populares"), int(ARGS.get("pagina", 1))
    if es_familia() and clave not in MENU_FAMILIA:
        clave = "infantil"
    _, ruta, params = LISTAS[clave]
    try:
        datos = tmdb(ruta, page=pagina, **params)
    except (URLError, OSError, ValueError) as e:
        xbmc.log(f"[peticiones] TMDB: {e}", xbmc.LOGWARNING)
        aviso("No se puede abrir el catálogo")
        return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    mas = None
    if pagina < min(datos.get("total_pages", 1), 20):
        mas = url(modo="lista", lista=clave, pagina=pagina + 1)
    listar(datos.get("results", []), mas)


def buscar():
    texto = ARGS.get("q")
    if not texto:
        texto = xbmcgui.Dialog().input("¿Qué peli buscas?")
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        if texto.strip():
            xbmc.executebuiltin(f"Container.Update({url(modo='buscar', q=texto.strip())})")
        return
    try:
        datos = tmdb("/search/movie", query=texto, include_adult="false", region="ES")
    except (URLError, OSError, ValueError) as e:
        xbmc.log(f"[peticiones] TMDB: {e}", xbmc.LOGWARNING)
        aviso("No se puede buscar ahora")
        return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    if not datos.get("results"):
        aviso("No he encontrado nada")
    listar(datos.get("results", []))


def pedidas():
    familia = es_familia()
    bib, todas = biblioteca(), leer_json(PEDIDAS, {})
    xbmcplugin.setContent(HANDLE, "movies")
    for tmdb_id, p in sorted(todas.items(), key=lambda kv: -kv[1].get("hora", 0)):
        if familia and p.get("perfil") != "Familia":
            continue
        peli = {"id": int(tmdb_id), "title": p.get("titulo"), "original_title": p.get("original"),
                "release_date": p.get("fecha_estreno", ""), "poster_path": p.get("poster"),
                "overview": "Pedida el " + time.strftime("%d/%m/%Y", time.localtime(p.get("hora", 0)))}
        xbmcplugin.addDirectoryItem(HANDLE, url(modo="pedir", id=tmdb_id), item_peli(peli, bib, todas), isFolder=False)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def telegram(texto):
    datos = urlencode({"chat_id": CONFIG["telegram_chat"], "text": texto, "disable_web_page_preview": "true"}).encode()
    with urlopen(Request(f"https://api.telegram.org/bot{CONFIG['telegram_token']}/sendMessage", data=datos),
                 timeout=15) as r:
        if not json.load(r).get("ok"):
            raise OSError("Telegram no ha aceptado el mensaje")


def pedir():
    tmdb_id = ARGS["id"]
    try:
        peli = tmdb(f"/movie/{tmdb_id}")
    except (URLError, OSError, ValueError) as e:
        xbmc.log(f"[peticiones] TMDB: {e}", xbmc.LOGWARNING)
        return aviso("No se puede pedir ahora")
    peli["genre_ids"] = [g["id"] for g in peli.get("genres", [])]
    familia = es_familia()
    if familia and not INFANTIL & set(peli["genre_ids"]):
        return aviso("Esa peli no es infantil")
    año = (peli.get("release_date") or "")[:4]
    nombre = peli.get("title") + (f" ({año})" if año else "")
    dialogo = xbmcgui.Dialog()

    tenemos = en_biblioteca(peli, biblioteca())
    if tenemos:
        if dialogo.yesno("Ya la tenemos", f"{nombre} ya está en Kodi.[CR]¿La pongo?", "No", "Ponerla"):
            rpc("Player.Open", item={"movieid": tenemos["movieid"]}, options={"resume": True})
        return
    todas = leer_json(PEDIDAS, {})
    if tmdb_id in todas:
        p = todas[tmdb_id]
        cuando = time.strftime("%d/%m/%Y", time.localtime(p.get("hora", 0)))
        return dialogo.ok("Ya está pedida", f"{nombre} se pidió el {cuando}.[CR]Saldrá aquí en cuanto esté.")

    resumen = (peli.get("overview") or "")[:300]
    if not dialogo.yesno("¿Pedir esta peli?", f"[B]{nombre}[/B][CR]{resumen}", "No", "Pedirla"):
        return
    if not CONFIG.get("telegram_token") or not CONFIG.get("telegram_chat"):
        return dialogo.ok("Pedir una peli", "Falta configurar Telegram. No se ha enviado.")
    perfil = "Familia" if familia else (rpc("Profiles.GetCurrentProfile").get("label") or "Kodi")
    lineas = [f"🎬 Petición: {nombre}"]
    if peli.get("original_title") and normal(peli["original_title"]) != normal(peli.get("title")):
        lineas.append(f"Título original: {peli['original_title']}")
    lineas.append(f"Desde {CONFIG.get('equipo', 'Kodi')}, perfil {perfil}")
    lineas.append(f"https://www.themoviedb.org/movie/{tmdb_id}")
    if peli.get("imdb_id"):
        lineas.append(f"https://www.imdb.com/title/{peli['imdb_id']}/")
    try:
        telegram("\n".join(lineas))
    except (URLError, OSError, ValueError) as e:
        xbmc.log(f"[peticiones] Telegram: {e}", xbmc.LOGWARNING)
        return dialogo.ok("Pedir una peli", "No se ha podido enviar. Prueba más tarde.")

    todas = leer_json(PEDIDAS, {})  # releer por si otro perfil ha pedido algo mientras
    todas[tmdb_id] = {"titulo": peli.get("title"), "original": peli.get("original_title"),
                      "fecha_estreno": peli.get("release_date") or "", "poster": peli.get("poster_path"),
                      "perfil": perfil, "hora": int(time.time())}
    os.makedirs(DATOS, exist_ok=True)
    with open(PEDIDAS + ".tmp", "w", encoding="utf-8") as f:
        json.dump(todas, f, ensure_ascii=False, indent=1)
    os.replace(PEDIDAS + ".tmp", PEDIDAS)
    aviso(f"Pedida: {nombre}")
    xbmc.executebuiltin("Container.Refresh")


if not CONFIG.get("tmdb"):
    xbmcgui.Dialog().ok("Pedir una peli", "Falta la clave de TMDB. Hay que volver a desplegar.")
    if HANDLE >= 0:
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
else:
    {"lista": lista, "buscar": buscar, "pedidas": pedidas, "pedir": pedir}.get(ARGS.get("modo"), raiz)()
