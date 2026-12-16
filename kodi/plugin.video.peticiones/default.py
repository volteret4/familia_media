"""Pedir pelis y series: catálogo de TMDB; las peticiones llegan por Telegram.

Lee special://masterprofile/addon_data/plugin.video.peticiones/config.json, que escribe el deploy:
  {"tmdb": clave v3 o token v4, "telegram_token": ..., "telegram_chat": ..., "equipo": "doctrina"}
Paneles: Pelis, Series, Documentales y «Para los enanos», que junta los tres solo con cosas infantiles.
Cada uno tiene Buscar, Mejor valoradas del año, Grandes clásicos y alguna lista más.
En el perfil «Familia» solo existe el panel de enanos (la URL no lo salta).
Las peticiones se guardan en pedidas.json, en la misma carpeta, para todos los perfiles.
Claves de pedidas.json: id de TMDB para pelis y documentales, «tv:<id>» para series.
"""
import json
import os
import sys
import time
import unicodedata
from itertools import zip_longest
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
AÑO = time.localtime().tm_year
DOCU = 99
# Pelis: «Familia» (con solo «Animación» se cuelan Evangelion y compañía). Series: «Infantil» («Familia» trae telenovelas)
INFANTIL = {"movie": {10751}, "tv": {10762}}
SIN_SERIE = {DOCU, 10763, 10764, 10767}  # documental, noticias, realities, entrevistas
SIN_ENANOS = {27, 53, 80, 10752}  # terror, thriller, crimen, bélica: hay animación que no es para ellos
KIDS_PELI = {"with_genres": "10751", "without_genres": "27,53,80,10752", "certification_country": "US",
             "certification.lte": "PG", "include_adult": "false"}
KIDS_SERIE = {"with_genres": "10762", "without_genres": "99,10763,10764,10767"}

# Panel: nombre, icono, pregunta al buscar, de dónde busca (movie/tv)
TIPOS = {
    "peli": ("Pelis", "DefaultMovies.png", "¿Qué peli buscas?", ["movie"]),
    "serie": ("Series", "DefaultTVShows.png", "¿Qué serie buscas?", ["tv"]),
    "docu": ("Documentales", "DefaultMovies.png", "¿Qué documental buscas?", ["movie"]),
    "enanos": ("Para los enanos", "DefaultMovies.png", "¿Qué buscas?", ["movie", "tv"]),
}


def disc(media, excluir=(), **params):
    """Fuente /discover; «__» en el nombre del parámetro es un punto (vote_count__gte → vote_count.gte)."""
    return media, f"/discover/{media}", {k.replace("__", "."): str(v) for k, v in params.items()}, set(excluir)


def mejor(media, excluir=(), **params):
    return disc(media, excluir, sort_by="vote_average.desc", **params)


# Listas de cada panel: clave, título y fuentes (si hay varias, se intercalan)
LISTAS = {
    "peli": [
        ("anio", f"Mejor valoradas de {AÑO}",
         [mejor("movie", {DOCU}, primary_release_year=AÑO, vote_count__gte=100, without_genres=DOCU)]),
        ("clasicos", "Grandes clásicos",
         [mejor("movie", {DOCU}, primary_release_date__lte=f"{AÑO - 25}-12-31", vote_count__gte=3000,
                without_genres=DOCU)]),
        ("populares", "Populares", [("movie", "/movie/popular", {"region": "ES"}, {DOCU})]),
        ("cines", "En cines", [("movie", "/movie/now_playing", {"region": "ES"}, set())]),
        ("pronto", "Próximamente", [("movie", "/movie/upcoming", {"region": "ES"}, set())]),
    ],
    "serie": [
        ("anio", f"Mejor valoradas de {AÑO}",
         [mejor("tv", SIN_SERIE, first_air_date_year=AÑO, vote_count__gte=50, without_genres="99,10763,10764,10767")]),
        ("clasicos", "Grandes clásicos",
         [mejor("tv", SIN_SERIE, first_air_date__lte=f"{AÑO - 15}-12-31", vote_count__gte=1000,
                without_genres="99,10763,10764,10767")]),
        ("populares", "Populares", [("tv", "/tv/popular", {}, SIN_SERIE)]),
        ("emision", "En emisión", [("tv", "/tv/on_the_air", {}, SIN_SERIE)]),
    ],
    "docu": [
        ("anio", f"Mejor valorados de {AÑO}",
         [mejor("movie", primary_release_year=AÑO, vote_count__gte=10, with_genres=DOCU)]),
        ("clasicos", "Grandes clásicos",
         [mejor("movie", primary_release_date__lte=f"{AÑO - 20}-12-31", vote_count__gte=300, with_genres=DOCU)]),
        ("populares", "Populares", [disc("movie", sort_by="popularity.desc", with_genres=DOCU)]),
    ],
    "enanos": [
        ("anio", f"Lo mejor de {AÑO}",
         [mejor("movie", primary_release_year=AÑO, vote_count__gte=20, **KIDS_PELI),
          mejor("tv", first_air_date_year=AÑO, vote_count__gte=5, **KIDS_SERIE)]),
        ("clasicos", "Grandes clásicos",
         [mejor("movie", primary_release_date__lte=f"{AÑO - 20}-12-31", vote_count__gte=1000, **KIDS_PELI),
          mejor("tv", first_air_date__lte=f"{AÑO - 15}-12-31", vote_count__gte=200, **KIDS_SERIE)]),
        ("populares", "Populares",
         [disc("movie", sort_by="popularity.desc", **KIDS_PELI), disc("tv", sort_by="popularity.desc", **KIDS_SERIE)]),
        ("nuevas", "Pelis nuevas",
         [disc("movie", sort_by="primary_release_date.desc", vote_count__gte=20, **KIDS_PELI)]),
    ],
}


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


def perfil_actual():
    return rpc("Profiles.GetCurrentProfile").get("label", "")


def tipo_actual():
    """En Familia siempre «enanos», venga lo que venga en la URL."""
    if perfil_actual() == "Familia":
        return "enanos"
    return ARGS.get("tipo") if ARGS.get("tipo") in TIPOS else None


def aviso(texto):
    xbmcgui.Dialog().notification("Pedir", texto, xbmcgui.NOTIFICATION_INFO, 5000)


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


def ficha(r, media):
    """Resultado de TMDB (peli o serie, lista o detalle) con los mismos campos."""
    generos = r.get("genre_ids") or [g["id"] for g in r.get("genres", [])]
    return {"media": media, "id": int(r["id"]),
            "titulo": r.get("title") or r.get("name") or r.get("original_title") or r.get("original_name") or "?",
            "original": r.get("original_title") or r.get("original_name") or "",
            "fecha": r.get("release_date") or r.get("first_air_date") or "",
            "poster": r.get("poster_path"), "fondo": r.get("backdrop_path"), "resumen": r.get("overview") or "",
            "nota": float(r.get("vote_average") or 0), "votos": int(r.get("vote_count") or 0),
            "pop": float(r.get("popularity") or 0), "generos": set(generos), "adulto": bool(r.get("adult"))}


def clave(f):
    return str(f["id"]) if f["media"] == "movie" else f"tv:{f['id']}"


def infantil(f):
    return bool(INFANTIL[f["media"]] & f["generos"]) and not SIN_ENANOS & f["generos"]


def nombre(f):
    año = f["fecha"][:4]
    return f["titulo"] + (f" ({año})" if año else "")


def biblioteca(media):
    """Lo que ya hay en Kodi (del perfil actual), por id de TMDB y por título + año."""
    metodo, campo = ("VideoLibrary.GetMovies", "movies") if media == "movie" else ("VideoLibrary.GetTVShows", "tvshows")
    por_id, por_titulo = {}, {}
    for p in rpc(metodo, properties=["uniqueid", "title", "originaltitle", "year"]).get(campo, []):
        tmdb_id = (p.get("uniqueid") or {}).get("tmdb")
        if tmdb_id:
            por_id[str(tmdb_id)] = p
        for t in (p.get("title"), p.get("originaltitle")):
            if t:
                por_titulo[(normal(t), p.get("year"))] = p
    return por_id, por_titulo


def en_biblioteca(f, bibs):
    por_id, por_titulo = bibs[f["media"]]
    año = int(f["fecha"][:4] or 0)
    return (por_id.get(str(f["id"])) or por_titulo.get((normal(f["titulo"]), año))
            or por_titulo.get((normal(f["original"]), año)))


def carpeta(etiqueta, destino, icono="DefaultFolder.png"):
    li = xbmcgui.ListItem(etiqueta)
    li.setArt({"icon": icono, "thumb": icono})
    xbmcplugin.addDirectoryItem(HANDLE, destino, li, isFolder=True)


def raiz():
    if perfil_actual() == "Familia":
        return panel("enanos")
    for t, (titulo, icono, _, _) in TIPOS.items():
        carpeta(titulo, url(modo="panel", tipo=t), icono)
    carpeta("Lo que hemos pedido", url(modo="pedidas"), "DefaultPlaylist.png")
    xbmcplugin.endOfDirectory(HANDLE)


def panel(tipo):
    titulo, icono, _, _ = TIPOS[tipo]
    xbmcplugin.setPluginCategory(HANDLE, titulo)
    carpeta("Buscar", url(modo="buscar", tipo=tipo), "DefaultAddonsSearch.png")
    for clave_lista, nombre_lista, _ in LISTAS[tipo]:
        carpeta(nombre_lista, url(modo="lista", tipo=tipo, lista=clave_lista), icono)
    carpeta("Lo que hemos pedido", url(modo="pedidas", tipo=tipo), "DefaultPlaylist.png")
    if perfil_actual() != "Familia":  # desde un widget de la Pi no hay otro camino a los demás paneles
        carpeta("Pedir otra cosa", BASE, "DefaultFolder.png")
    xbmcplugin.endOfDirectory(HANDLE)


def item(f, bibs, pedidas, tipo):
    etiqueta = nombre(f)
    if tipo == "enanos" and f["media"] == "tv":
        etiqueta += "  [COLOR grey]serie[/COLOR]"
    if en_biblioteca(f, bibs):
        etiqueta += "  [COLOR lime]En Kodi[/COLOR]"
    elif clave(f) in pedidas:
        etiqueta += "  [COLOR yellow]Pedido[/COLOR]"
    li = xbmcgui.ListItem(etiqueta)
    arte = {}
    if f["poster"]:
        arte.update(poster=IMG + "w500" + f["poster"], thumb=IMG + "w342" + f["poster"])
    if f["fondo"]:
        arte["fanart"] = IMG + "w1280" + f["fondo"]
    li.setArt(arte)
    info = li.getVideoInfoTag()
    info.setMediaType("movie" if f["media"] == "movie" else "tvshow")
    info.setTitle(f["titulo"])
    info.setOriginalTitle(f["original"])
    info.setPlot(f["resumen"])
    if f["fecha"][:4]:
        info.setYear(int(f["fecha"][:4]))
    if f["nota"]:
        info.setRating(f["nota"], f["votos"], "tmdb", True)
    li.setProperty("IsPlayable", "false")
    return li


def listar(fichas, tipo, mas=None):
    bibs = {m: biblioteca(m) for m in TIPOS[tipo][3]}
    pedidas = leer_json(PEDIDAS, {})
    xbmcplugin.setContent(HANDLE, "movies" if tipo != "serie" else "tvshows")
    vistas = set()
    for f in fichas:
        if f["adulto"] or clave(f) in vistas or (tipo == "enanos" and not infantil(f)):
            continue
        vistas.add(clave(f))
        destino = url(modo="pedir", tipo=tipo, media=f["media"], id=f["id"])
        xbmcplugin.addDirectoryItem(HANDLE, destino, item(f, bibs, pedidas, tipo), isFolder=False)
    if mas:
        carpeta("Más…", mas)
        # El widget de la Pi enseña una lista suelta: desde aquí se llega a buscar y al resto
        carpeta("Buscar y otras listas", url(modo="panel", tipo=tipo), "DefaultAddonsSearch.png")
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def fallo(e, texto):
    xbmc.log(f"[peticiones] TMDB: {e}", xbmc.LOGWARNING)
    aviso(texto)
    xbmcplugin.endOfDirectory(HANDLE, succeeded=False)


def lista():
    tipo = tipo_actual() or "peli"
    listas = {c: fs for c, _, fs in LISTAS[tipo]}
    clave_lista = ARGS.get("lista") if ARGS.get("lista") in listas else LISTAS[tipo][0][0]
    fuentes = listas[clave_lista]
    pagina = int(ARGS.get("pagina", 1))
    tandas, paginas = [], 1
    try:
        for media, ruta, params, excluir in fuentes:
            datos = tmdb(ruta, page=pagina, **params)
            paginas = max(paginas, datos.get("total_pages", 1))
            tandas.append([f for f in (ficha(r, media) for r in datos.get("results", [])) if not excluir & f["generos"]])
    except (URLError, OSError, ValueError) as e:
        return fallo(e, "No se puede abrir el catálogo")
    fichas = [f for grupo in zip_longest(*tandas) for f in grupo if f]
    mas = url(modo="lista", tipo=tipo, lista=clave_lista, pagina=pagina + 1) if pagina < min(paginas, 20) else None
    listar(fichas, tipo, mas)


def buscar():
    tipo = tipo_actual() or "peli"
    texto = ARGS.get("q")
    if not texto:
        texto = xbmcgui.Dialog().input(TIPOS[tipo][2])
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        if texto.strip():
            xbmc.executebuiltin(f"Container.Update({url(modo='buscar', tipo=tipo, q=texto.strip())})")
        return
    fichas = []
    try:
        for media in TIPOS[tipo][3]:
            datos = tmdb(f"/search/{media}", query=texto, include_adult="false", region="ES")
            fichas += [ficha(r, media) for r in datos.get("results", [])]
    except (URLError, OSError, ValueError) as e:
        return fallo(e, "No se puede buscar ahora")
    if tipo == "docu":  # primero los documentales; si TMDB no marca ninguno, todo
        fichas = [f for f in fichas if DOCU in f["generos"]] or fichas
    if len(TIPOS[tipo][3]) > 1:
        fichas.sort(key=lambda f: -f["pop"])
    if not fichas:
        aviso("No he encontrado nada")
    listar(fichas, tipo)


def de_este_panel(p, tipo):
    if tipo == "enanos":
        return p.get("enanos") or p.get("perfil") == "Familia"
    return not tipo or p.get("tipo", "peli") == tipo


def pedidas():
    tipo = tipo_actual()
    todas = leer_json(PEDIDAS, {})
    fichas = []
    for k, p in sorted(todas.items(), key=lambda kv: -kv[1].get("hora", 0)):
        if not de_este_panel(p, tipo):
            continue
        fichas.append({"media": p.get("media", "movie"), "id": int(k.split(":")[-1]), "titulo": p.get("titulo") or "?",
                       "original": p.get("original") or "", "fecha": p.get("fecha_estreno") or "",
                       "poster": p.get("poster"), "fondo": None, "nota": 0, "votos": 0, "pop": 0, "adulto": False,
                       "generos": set(INFANTIL[p.get("media", "movie")]) if tipo == "enanos" else set(),
                       "resumen": "Pedido el " + time.strftime("%d/%m/%Y", time.localtime(p.get("hora", 0)))})
    if tipo:
        listar(fichas, tipo)
        return
    # Sin panel (Adultos, «Lo que hemos pedido» de la raíz): todo, cada cosa a su panel
    bibs = {m: biblioteca(m) for m in ("movie", "tv")}
    xbmcplugin.setContent(HANDLE, "movies")
    for f in fichas:
        p = todas[clave(f)]
        t = "enanos" if p.get("enanos") else p.get("tipo", "peli")
        destino = url(modo="pedir", tipo=t, media=f["media"], id=f["id"])
        xbmcplugin.addDirectoryItem(HANDLE, destino, item(f, bibs, todas, None), isFolder=False)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def telegram(texto, botones=None):
    campos = {"chat_id": CONFIG["telegram_chat"], "text": texto, "disable_web_page_preview": "true"}
    if botones:  # los atiende el orquestador de Tdarr en pepecono, que lee este mismo bot
        campos["reply_markup"] = json.dumps({"inline_keyboard": botones})
    datos = urlencode(campos).encode()
    with urlopen(Request(f"https://api.telegram.org/bot{CONFIG['telegram_token']}/sendMessage", data=datos),
                 timeout=15) as r:
        if not json.load(r).get("ok"):
            raise OSError("Telegram no ha aceptado el mensaje")


def guardar_pedida(f, tipo, perfil):
    todas = leer_json(PEDIDAS, {})  # releer por si otro perfil ha pedido algo mientras
    todas[clave(f)] = {"titulo": f["titulo"], "original": f["original"], "fecha_estreno": f["fecha"],
                       "poster": f["poster"], "media": f["media"], "tipo": tipo, "enanos": tipo == "enanos",
                       "perfil": perfil, "hora": int(time.time())}
    os.makedirs(DATOS, exist_ok=True)
    with open(PEDIDAS + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(todas, fh, ensure_ascii=False, indent=1)
    os.replace(PEDIDAS + ".tmp", PEDIDAS)


def pedir():
    tipo = tipo_actual() or "peli"
    media = "tv" if ARGS.get("media") == "tv" else "movie"
    try:
        datos = tmdb(f"/{media}/{int(ARGS['id'])}", append_to_response="external_ids")
    except (URLError, OSError, ValueError, KeyError) as e:
        xbmc.log(f"[peticiones] TMDB: {e}", xbmc.LOGWARNING)
        return aviso("No se puede pedir ahora")
    f = ficha(datos, media)
    if tipo == "enanos" and not infantil(f):
        return aviso("Eso no es para los enanos")
    cosa = "serie" if media == "tv" else "documental" if DOCU in f["generos"] else "peli"
    dialogo = xbmcgui.Dialog()

    tenemos = en_biblioteca(f, {media: biblioteca(media)})
    if tenemos:
        if dialogo.yesno("Ya está en Kodi", f"{nombre(f)} ya está en Kodi.[CR]¿Lo pongo?", "No", "Ponerlo"):
            if media == "movie":
                rpc("Player.Open", item={"movieid": tenemos["movieid"]}, options={"resume": True})
            else:
                xbmc.executebuiltin(f"ActivateWindow(Videos,videodb://tvshows/titles/{tenemos['tvshowid']}/,return)")
        return
    todas = leer_json(PEDIDAS, {})
    if clave(f) in todas:
        cuando = time.strftime("%d/%m/%Y", time.localtime(todas[clave(f)].get("hora", 0)))
        return dialogo.ok("Ya está pedido", f"{nombre(f)} se pidió el {cuando}.[CR]Saldrá en Kodi en cuanto esté.")

    resumen = f["resumen"][:300]
    if not dialogo.yesno(f"¿Pedir {'este' if cosa == 'documental' else 'esta'} {cosa}?", f"[B]{nombre(f)}[/B][CR]{resumen}", "No", "Pedirlo"):
        return
    if not CONFIG.get("telegram_token") or not CONFIG.get("telegram_chat"):
        return dialogo.ok("Pedir", "Falta configurar Telegram. No se ha enviado.")
    perfil = perfil_actual() or "Kodi"
    icono = {"serie": "📺", "documental": "🎥"}.get(cosa, "🎬")
    lineas = [f"{icono} Petición de {cosa}: {nombre(f)}"]
    if f["original"] and normal(f["original"]) != normal(f["titulo"]):
        lineas.append(f"Título original: {f['original']}")
    if tipo == "enanos":
        lineas.append("🧸 Para Enanos")
    lineas.append(f"Desde {CONFIG.get('equipo', 'Kodi')}, perfil {perfil}")
    lineas.append(f"https://www.themoviedb.org/{media}/{f['id']}")
    imdb = datos.get("imdb_id") or (datos.get("external_ids") or {}).get("imdb_id")
    if imdb:
        lineas.append(f"https://www.imdb.com/title/{imdb}/")
    try:
        # Pelis y documentales: en pepecono se buscan en HD-Olimpo y la versión elegida va a qBittorrent
        hdo = [[{"text": "🔎 Buscar en HD-Olimpo", "callback_data": f"hdo:b:{f['id']}"}]] if media == "movie" else None
        telegram("\n".join(lineas), hdo)
    except (URLError, OSError, ValueError) as e:
        xbmc.log(f"[peticiones] Telegram: {e}", xbmc.LOGWARNING)
        return dialogo.ok("Pedir", "No se ha podido enviar. Prueba más tarde.")
    guardar_pedida(f, tipo, perfil)
    aviso(f"Pedido: {nombre(f)}")
    xbmc.executebuiltin("Container.Refresh")


if not CONFIG.get("tmdb"):
    xbmcgui.Dialog().ok("Pedir", "Falta la clave de TMDB. Hay que volver a desplegar.")
    if HANDLE >= 0:
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
else:
    modo = ARGS.get("modo")
    if modo == "panel":
        panel(tipo_actual() or "peli")
    else:
        {"lista": lista, "buscar": buscar, "pedidas": pedidas, "pedir": pedir}.get(modo, raiz)()
