#!/usr/bin/env python3
"""configurar.py <carpeta .kodi> <fichero .env>: deja Kodi con los perfiles Adultos (PIN) y Familia.

Corre con Kodi PARADO y se puede repetir. No imprime credenciales.
  Adultos  perfil maestro: pelis, series, documentales, enanos y los dos Navidrome.
  Familia  entra solo al arrancar: solo Enanos y los dos Navidrome, con los ajustes bloqueados.
  Los dos  «Pedir pelis y series» (plugin.video.peticiones), con la configuración en el perfil maestro.
  Los dos  tema Arctic Zephyr Mod (el de pollo_media) con un menú propio: una entrada por cosa y un solo
           widget en cada una, para que no se pierdan.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape, quoteattr

MEDIA = "/mnt/NFS"
DB, DB_ADDONS = "MyVideos131.db", "Addons33.db"  # Kodi 21
ADDONS = ["plugin.audio.subsonic", "plugin.audio.subsonic.mix", "resource.language.es_es", "script.familia.voz",
          "plugin.video.peticiones",
          "script.module.imdbratings"]  # lo necesita el scraper de pelis; desactivado, la búsqueda de títulos falla
REPO = Path(__file__).resolve().parent / "repo"  # tema y dependencias, de repo.py
TEMA = "skin.arctic.zephyr.mod"
PELIS, SERIES = "movies", "tvshows"
SCRAPER = {PELIS: "metadata.themoviedb.org.python", SERIES: "metadata.tvshows.themoviedb.org.python"}
OPCIONES = {
    PELIS: '<settings version="2"><setting id="language">es-ES</setting><setting id="searchlanguage">es-ES</setting><setting id="tmdbcertcountry">es</setting></settings>',
    SERIES: '<settings version="2"><setting id="languageDetails">es-ES</setting><setting id="tmdbcertcountry">es</setting></settings>',
}
ENANOS = [("Enanos: películas", f"{MEDIA}/Enanos/pelis/", PELIS), ("Enanos: series", f"{MEDIA}/Enanos/series/", SERIES)]
ADULTOS = [("Películas", f"{MEDIA}/pelis/", PELIS), ("Series", f"{MEDIA}/series/", SERIES),
           ("Documentales", f"{MEDIA}/documentales/", PELIS)]  # Kodi solo admite un tipo por carpeta


def escribir(ruta, texto, privado=False):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")
    if privado:
        ruta.chmod(0o600)


def leer_env(ruta):
    env = {}
    for linea in Path(ruta).read_text().splitlines():
        if "=" in linea and not linea.lstrip().startswith("#"):
            clave, valor = linea.split("=", 1)
            env[clave.strip()] = valor.strip()
    faltan = [k for k in ("PIN_ADULTOS", "KODI_USER", "KODI_PASS", "NAVIDROME_HOST", "NAVIDROME_USER",
                          "NAVIDROME_PASS", "NAVIDROME_MIX_USER", "NAVIDROME_MIX_PASS") if not env.get(k)]
    if faltan:
        sys.exit("Faltan en .env: " + ", ".join(faltan))
    if not env["PIN_ADULTOS"].isdigit():
        sys.exit("PIN_ADULTOS tiene que ser numérico")
    return env


def perfiles(kodi, pin):
    codigo = hashlib.md5(pin.encode()).hexdigest()  # formato de Kodi
    def perfil(num, nombre, carpeta, modo, clave, bloqueado):
        b = "true" if bloqueado else "false"
        return f"""    <profile>
        <id>{num}</id>
        <name>{nombre}</name>
        <directory pathversion="1">{carpeta}</directory>
        <thumbnail pathversion="1"></thumbnail>
        <hasdatabases>true</hasdatabases>
        <canwritedatabases>true</canwritedatabases>
        <hassources>true</hassources>
        <canwritesources>{"false" if bloqueado else "true"}</canwritesources>
        <lockaddonmanager>{b}</lockaddonmanager>
        <locksettings>{1 if bloqueado else 0}</locksettings>
        <lockfiles>{b}</lockfiles>
        <lockmusic>false</lockmusic>
        <lockvideo>false</lockvideo>
        <lockpictures>false</lockpictures>
        <lockprograms>{b}</lockprograms>
        <lockgames>{b}</lockgames>
        <lockmode>{modo}</lockmode>
        <lockcode>{clave}</lockcode>
        <lastdate></lastdate>
    </profile>
"""
    escribir(kodi / "userdata/profiles.xml", f"""<profiles>
    <lastloaded>1</lastloaded>
    <useloginscreen>false</useloginscreen>
    <autologin>1</autologin>
    <nextIdProfile>2</nextIdProfile>
{perfil(0, "Adultos", "special://masterprofile/", 1, codigo, False)}{perfil(1, "Familia", "profiles/familia/", 0, "", True)}</profiles>
""", privado=True)


def fuentes(base, lista):
    filas = "".join(f'    <source><name>{escape(n)}</name><path pathversion="1">{p}</path><allowsharing>true</allowsharing></source>\n'
                    for n, p, _ in lista)
    escribir(base / "sources.xml", f"""<sources>
  <video>
    <default pathversion="1"/>
{filas}  </video>
  <music><default pathversion="1"/></music>
</sources>
""")


def biblioteca(base, plantilla, lista):
    ruta = base / "Database" / DB
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if not ruta.exists():  # base vacía con el mismo esquema que la del perfil maestro
        origen, nueva = sqlite3.connect(f"file:{plantilla}?mode=ro", uri=True), sqlite3.connect(ruta)
        for orden in ("table", "index", "view", "trigger"):
            for (sql,) in origen.execute("SELECT sql FROM sqlite_master WHERE type=? AND sql IS NOT NULL AND name NOT LIKE 'sqlite_%'", (orden,)).fetchall():
                nueva.execute(sql)
        for tabla in ("version", "videoversiontype"):
            for fila in origen.execute(f"SELECT * FROM {tabla}").fetchall():
                nueva.execute(f"INSERT INTO {tabla} VALUES ({','.join('?' * len(fila))})", fila)
        nueva.commit()
        nueva.close()
        origen.close()
    c = sqlite3.connect(ruta)
    for _, camino, tipo in lista:
        valores = (tipo, SCRAPER[tipo], 2147483647 if tipo == PELIS else 0, OPCIONES[tipo], camino)
        if c.execute("""UPDATE path SET strContent=?, strScraper=?, scanRecursive=?, useFolderNames=0, strSettings=?,
                        noUpdate=0, exclude=0, allAudio=0 WHERE strPath=?""", valores).rowcount == 0:
            c.execute("""INSERT INTO path (strContent, strScraper, scanRecursive, useFolderNames, strSettings, noUpdate,
                         exclude, allAudio, strPath) VALUES (?,?,?,0,?,0,0,0,?)""", valores)
    c.commit()
    c.close()


def activar_addons(base, plantilla, addons):
    """Sin esto Kodi pregunta en pantalla por cada addon copiado a mano y se queda esperando."""
    ruta = base / "Database" / DB_ADDONS
    if not ruta.exists():
        origen, nueva = sqlite3.connect(f"file:{plantilla}?mode=ro", uri=True), sqlite3.connect(ruta)
        origen.backup(nueva)
        nueva.close()
        origen.close()
    c = sqlite3.connect(ruta)
    for addon in addons:
        if c.execute("UPDATE installed SET enabled=1, disabledReason=0 WHERE addonID=?", (addon,)).rowcount == 0:
            c.execute("INSERT INTO installed (addonID, enabled, installDate, disabledReason) VALUES (?,1,datetime('now'),0)", (addon,))
    c.commit()
    c.close()


def ajustes(base, env):
    valores = {
        "services.webserver": "true", "services.webserverport": "8080",
        "services.webserverauthentication": "true",
        "services.webserverusername": env["KODI_USER"], "services.webserverpassword": env["KODI_PASS"],
        "services.zeroconf": "true", "services.esenabled": "true", "services.esallinterfaces": "true",
        "videoplayer.adjustrefreshrate": "2", "videolibrary.updateonstartup": "true",
        "addons.unknownsources": "true", "addons.updatemode": "1",
        "locale.language": "resource.language.es_es", "locale.country": "España",
        "lookandfeel.skin": TEMA,
        # subtítulos en castellano (Subdivx, como en la Pi; Subtis de reserva), sin pausar al buscarlos
        "subtitles.languages": "Spanish", "subtitles.movie": "service.subtitles.subdivx",
        "subtitles.tv": "service.subtitles.subdivx", "subtitles.pauseonsearch": "false",
    }
    ruta = base / "guisettings.xml"
    raiz = ET.parse(ruta).getroot() if ruta.exists() else ET.Element("settings", version="2")
    existentes = {s.get("id"): s for s in raiz.iter("setting")}
    for clave, valor in valores.items():
        nodo = existentes.get(clave)
        if nodo is None:
            nodo = ET.SubElement(raiz, "setting", id=clave)
        nodo.attrib.pop("default", None)
        nodo.text = valor
    ET.ElementTree(raiz).write(ruta, encoding="utf-8")
    ruta.chmod(0o600)


def navidrome(base, env):
    for addon, prefijo in (("plugin.audio.subsonic", "NAVIDROME"), ("plugin.audio.subsonic.mix", "NAVIDROME_MIX")):
        valores = {"subsonic_url": f"http://{env['NAVIDROME_HOST']}", "port": "4533",
                   "username": env[f"{prefijo}_USER"], "password": env[f"{prefijo}_PASS"],
                   "apiversion": "1.16.0", "legacyauth": "false", "useget": "true", "scrobble": "true"}
        filas = "".join(f'    <setting id="{k}">{escape(v)}</setting>\n' for k, v in valores.items())
        escribir(base / "addon_data" / addon / "settings.xml", f'<settings version="2">\n{filas}</settings>\n', privado=True)


def trakt(base):
    """script.trakt sin preguntar nota al acabar cada peli o capítulo. Solo la primera vez: no pisa la autorización."""
    ruta = base / "addon_data/script.trakt/settings.xml"
    if ruta.exists():
        return
    filas = "".join(f'    <setting id="{k}">{v}</setting>\n' for k, v in (("rate_movie", "false"), ("rate_episode", "false")))
    escribir(ruta, f'<settings version="2">\n{filas}</settings>\n')


def peticiones(maestro, env):
    """Solo en el perfil maestro: el addon la lee desde ahí también en Familia."""
    claves = ("TMDB_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
    if not all(env.get(k) for k in claves):
        print("aviso: sin " + ", ".join(k for k in claves if not env.get(k)) + " en .env, «Pedir pelis y series» no funcionará")
        return
    config = {"tmdb": env["TMDB_API_KEY"], "telegram_token": env["TELEGRAM_BOT_TOKEN"],
              "telegram_chat": env["TELEGRAM_CHAT_ID"], "equipo": "doctrina"}
    escribir(maestro / "addon_data/plugin.video.peticiones/config.json", json.dumps(config), privado=True)


def lista_inteligente(base, nombre, titulo, tipo, regla, camino, orden="sorttitle", sentido="ascending"):
    escribir(base / "playlists/video" / f"{nombre}.xsp", f"""<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>
<smartplaylist type="{tipo}">
    <name>{escape(titulo)}</name>
    <match>all</match>
    <rule field="path" operator="{regla}"><value>{camino}</value></rule>
    <order direction="{sentido}">{orden}</order>
</smartplaylist>
""")
    return titulo, f'ActivateWindow(Videos,"special://profile/playlists/video/{nombre}.xsp",return)'


def favoritos(base, adultos):
    enanos = f"{MEDIA}/Enanos/"
    menu = []
    if adultos:
        menu += [lista_inteligente(base, "pelis", "Películas", PELIS, "startswith", f"{MEDIA}/pelis/"),
                 lista_inteligente(base, "series", "Series", SERIES, "doesnotcontain", enanos),
                 lista_inteligente(base, "documentales", "Documentales", PELIS, "startswith", f"{MEDIA}/documentales/")]
    menu += [lista_inteligente(base, "enanos_pelis", "Enanos: películas", PELIS, "contains", enanos),
             lista_inteligente(base, "enanos_series", "Enanos: series", SERIES, "contains", enanos),
             ("Pedir pelis y series", "ActivateWindow(Videos,plugin://plugin.video.peticiones/,return)"),
             ("Música", "ActivateWindow(Music,plugin://plugin.audio.subsonic/,return)"),
             ("Música (mix)", "ActivateWindow(Music,plugin://plugin.audio.subsonic.mix/,return)"),
             ("Volver a Familia", "LoadProfile(Familia)") if adultos else ("Adultos (PIN)", "LoadProfile(Adultos,prompt)")]
    filas = "".join(f"    <favourite name={quoteattr(n)}>{escape(a)}</favourite>\n" for n, a in menu)
    escribir(base / "favourites.xml", f"<favourites>\n{filas}</favourites>\n")


def nodo(base, ruta, etiqueta, icono, destino="", orden=1):
    camino = f"\n\t<path>{escape(destino)}</path>" if destino else ""
    escribir(base / "library" / f"{ruta}.xml", f"""<?xml version="1.0" encoding="UTF-8"?>
<node order="{orden}" type="folder">
\t<label>{escape(etiqueta)}</label>
\t<icon>{icono}</icon>{camino}
</node>
""")


def tema(base, adultos):
    """Menú de inicio de Arctic Zephyr (Skin Shortcuts), como kodi/menu.py de pollo_media pero con un solo widget
    por entrada. Se rehace en cada despliegue: los cambios hechos desde el tema se pierden."""
    listas, enanos = "special://profile/playlists/video", f"{MEDIA}/Enanos/"
    pedir, musica = "plugin://plugin.video.peticiones/", "plugin://plugin.audio.subsonic/"
    ultimo = musica + "?action=list_albums&page=1&query_args=" + quote('{"ltype": "newest"}', safe="").replace("%20", "+") + "&menu_id=albums_newest"
    nuevas = lambda nombre, titulo, tipo, regla, camino: lista_inteligente(base, nombre, titulo, tipo, regla, camino, "dateadded", "descending")
    abrir = lambda nombre: f"ActivateWindow(Videos,{listas}/{nombre}.xsp,return)"
    lista = lambda nombre: f"{listas}/{nombre}.xsp"
    # Enanos: una carpeta con Pelis y Series. Con library/video propio Kodi deja de leer el del sistema: se copia entero
    if not (base / "library/video").is_dir():
        shutil.copytree("/usr/share/kodi/system/library/video", base / "library/video")
    nodo(base, "video/enanos/index", "Enanos", "DefaultMovies.png", orden=4)
    nodo(base, "video/enanos/pelis", "Pelis", "DefaultMovies.png", lista("enanos_pelis"), 1)
    nodo(base, "video/enanos/series", "Series", "DefaultTVShows.png", lista("enanos_series"), 2)

    # etiqueta, id, icono, acción, widget (título, ruta, ventana, proporción) o None
    if adultos:
        nuevas("pelis_nuevas", "Últimas pelis", PELIS, "startswith", f"{MEDIA}/pelis/")
        nuevas("series_nuevas", "Últimas series", SERIES, "doesnotcontain", enanos)
        menu = [("Pelis", "pelis", "film.png", abrir("pelis"), ("Últimas pelis", lista("pelis_nuevas"), "videos", "Poster")),
                ("Series", "series", "tv.png", abrir("series"), ("Últimas series", lista("series_nuevas"), "videos", "Poster")),
                ("Documentales", "documentales", "world.png", abrir("documentales"),
                 ("Documentales", lista("documentales"), "videos", "Poster")),
                ("Enanos", "enanos", "lightbulb.png", "ActivateWindow(Videos,library://video/enanos/,return)",
                 ("Series de enanos", lista("enanos_series"), "videos", "Poster"))]
    else:
        menu = [("Pelis", "pelis", "film.png", abrir("enanos_pelis"), ("Pelis", lista("enanos_pelis"), "videos", "Poster")),
                ("Series", "series", "tv.png", abrir("enanos_series"), ("Series", lista("enanos_series"), "videos", "Poster"))]
    menu += [("Buscar", "buscar", "search.png", "RunScript(script.globalsearch)", None),
             ("Música", "musica", "songs.png", f"ActivateWindow(Music,{musica},return)",
              ("Navidrome: lo último", ultimo, "music", "Square")),
             ("Pedir", "pedir", "wand.png", f"ActivateWindow(Videos,{pedir},return)",
              ("Lo mejor del año", pedir + "?modo=lista&tipo=" + ("peli" if adultos else "enanos") + "&lista=anio", "videos", "Poster"))]
    menu += [("Familia", "familia", "logout.png", "LoadProfile(Familia)", None),
             ("10004", "settings", "settings.png", "ActivateWindow(Settings)", None)] if adultos else \
            [("Adultos", "adultos", "keys.png", "LoadProfile(Adultos,prompt)", None)]

    raiz, propiedades = ET.Element("shortcuts"), []
    for etiqueta, ident, icono, accion, widget in menu:
        entrada = ET.SubElement(raiz, "shortcut")
        for campo, valor in (("label", etiqueta), ("label2", "Common Shortcut"), ("defaultID", ident),
                             ("icon", f"special://skin/extras/icons/{icono}"), ("action", accion)):
            ET.SubElement(entrada, campo).text = valor
        titulo, ruta, ventana, proporcion = widget or ("", "noop", "videos", "Poster")  # sin widget: pelis al azar
        for clave, valor in (("widgetEnable", "yes"), ("widget", "custom"), ("widgetName", titulo),
                             ("widgetType", ventana), ("widgetTarget", ventana), ("widgetPath", ruta),
                             ("widgetaspect", proporcion)):
            if valor:
                propiedades.append(["mainmenu", ident, clave, valor])
    ET.indent(raiz, "    ")
    carpeta = base / "addon_data/script.skinshortcuts"
    escribir(carpeta / "mainmenu.DATA.xml", '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(raiz, encoding="unicode") + "\n")
    escribir(carpeta / f"{TEMA}.properties", json.dumps(propiedades, indent=4))
    for viejo in carpeta.glob("*.hash"):  # sin sus hashes Skin Shortcuts regenera el menú
        viejo.unlink()


def main():
    kodi, env = Path(sys.argv[1]), leer_env(sys.argv[2])
    os.umask(0o022)
    maestro, familia = kodi / "userdata", kodi / "userdata/profiles/familia"
    for nombre in (DB, DB_ADDONS):
        if not (maestro / "Database" / nombre).exists():
            sys.exit(f"No encuentro {nombre}: ¿ha cambiado la versión de Kodi?")
    familia.mkdir(parents=True, exist_ok=True)
    perfiles(kodi, env["PIN_ADULTOS"])
    instalados = {d.name for d in (kodi / "addons").iterdir()} | {d.name for d in Path("/usr/share/kodi/addons").iterdir()}
    addons = ADDONS + sorted(d.name for d in REPO.iterdir() if d.name in instalados) if REPO.is_dir() else ADDONS
    for base, lista, adultos in ((maestro, ADULTOS + ENANOS, True), (familia, ENANOS, False)):
        fuentes(base, lista)
        biblioteca(base, maestro / "Database" / DB, lista)
        activar_addons(base, maestro / "Database" / DB_ADDONS, addons)
        ajustes(base, env)
        navidrome(base, env)
        favoritos(base, adultos)
        tema(base, adultos)
        trakt(base)
    peticiones(maestro, env)
    print("perfiles Adultos (con PIN) y Familia configurados")


main()
