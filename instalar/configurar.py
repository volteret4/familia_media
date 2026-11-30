#!/usr/bin/env python3
"""configurar.py <carpeta .kodi> <fichero .env>: deja Kodi con los perfiles Adultos (PIN) y Familia.

Corre con Kodi PARADO y se puede repetir. No imprime credenciales.
  Adultos  perfil maestro: pelis, series, documentales, enanos y los dos Navidrome.
  Familia  entra solo al arrancar: solo Enanos y los dos Navidrome, con los ajustes bloqueados.
  Los dos  «Pedir pelis y series» (plugin.video.peticiones), con la configuración en el perfil maestro.
"""
import hashlib
import json
import os
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

MEDIA = "/mnt/NFS"
DB, DB_ADDONS = "MyVideos131.db", "Addons33.db"  # Kodi 21
ADDONS = ["plugin.audio.subsonic", "plugin.audio.subsonic.mix", "resource.language.es_es", "script.familia.voz",
          "plugin.video.peticiones"]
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


def activar_addons(base, plantilla):
    """Sin esto Kodi pregunta en pantalla por cada addon copiado a mano y se queda esperando."""
    ruta = base / "Database" / DB_ADDONS
    if not ruta.exists():
        origen, nueva = sqlite3.connect(f"file:{plantilla}?mode=ro", uri=True), sqlite3.connect(ruta)
        origen.backup(nueva)
        nueva.close()
        origen.close()
    c = sqlite3.connect(ruta)
    for addon in ADDONS:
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


def peticiones(maestro, env):
    """Solo en el perfil maestro: el addon la lee desde ahí también en Familia."""
    claves = ("TMDB_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
    if not all(env.get(k) for k in claves):
        print("aviso: sin " + ", ".join(k for k in claves if not env.get(k)) + " en .env, «Pedir pelis y series» no funcionará")
        return
    config = {"tmdb": env["TMDB_API_KEY"], "telegram_token": env["TELEGRAM_BOT_TOKEN"],
              "telegram_chat": env["TELEGRAM_CHAT_ID"], "equipo": "doctrina"}
    escribir(maestro / "addon_data/plugin.video.peticiones/config.json", json.dumps(config), privado=True)


def lista_inteligente(base, nombre, titulo, tipo, regla, camino):
    escribir(base / "playlists/video" / f"{nombre}.xsp", f"""<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>
<smartplaylist type="{tipo}">
    <name>{escape(titulo)}</name>
    <match>all</match>
    <rule field="path" operator="{regla}"><value>{camino}</value></rule>
    <order direction="ascending">sorttitle</order>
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


def main():
    kodi, env = Path(sys.argv[1]), leer_env(sys.argv[2])
    os.umask(0o022)
    maestro, familia = kodi / "userdata", kodi / "userdata/profiles/familia"
    for nombre in (DB, DB_ADDONS):
        if not (maestro / "Database" / nombre).exists():
            sys.exit(f"No encuentro {nombre}: ¿ha cambiado la versión de Kodi?")
    familia.mkdir(parents=True, exist_ok=True)
    perfiles(kodi, env["PIN_ADULTOS"])
    for base, lista, adultos in ((maestro, ADULTOS + ENANOS, True), (familia, ENANOS, False)):
        fuentes(base, lista)
        biblioteca(base, maestro / "Database" / DB, lista)
        activar_addons(base, maestro / "Database" / DB_ADDONS)
        ajustes(base, env)
        navidrome(base, env)
        favoritos(base, adultos)
    peticiones(maestro, env)
    print("perfiles Adultos (con PIN) y Familia configurados")


main()
