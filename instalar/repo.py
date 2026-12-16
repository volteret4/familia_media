#!/usr/bin/env python3
"""repo.py <destino> <addon>...: baja del repositorio oficial de Kodi (Omega) los addons y todas sus dependencias.

Corre en el equipo que despliega (deploy.sh). Deja cada addon descomprimido en <destino>/<id>; instalar.sh
solo copia los que doctrina aún no tiene, y así no pisa los que Kodi ya ha actualizado.
"""
import gzip
import io
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

REPO = "https://mirrors.kodi.tv/addons/omega"


def bajar(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def main():
    destino, pedidos = Path(sys.argv[1]), sys.argv[2:]
    indice = {a.get("id"): a for a in ET.fromstring(gzip.decompress(bajar(f"{REPO}/addons.xml.gz"))).findall("addon")}
    hechos, pila = [], list(pedidos)
    while pila:
        ident = pila.pop()
        if ident in hechos:
            continue
        addon = indice.get(ident)
        if addon is None:  # p. ej. script.module.pil: en Arch lo trae el paquete de Kodi
            print(f"aviso: {ident} no está en el repositorio de Kodi; tiene que venir con Kodi")
            hechos.append(ident)
            continue
        hechos.append(ident)
        pila += [i.get("addon") for i in addon.iter("import")
                 if not i.get("addon").startswith("xbmc.") and i.get("optional") != "true"]
    destino.mkdir(parents=True, exist_ok=True)
    hechos = [i for i in hechos if i in indice]
    for ident in hechos:
        version = indice[ident].get("version")
        zipfile.ZipFile(io.BytesIO(bajar(f"{REPO}/{ident}/{ident}-{version}.zip"))).extractall(destino)
    print(f"{len(hechos)} addons del repositorio de Kodi:", " ".join(sorted(hechos)))


main()
