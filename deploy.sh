#!/usr/bin/env bash
#
# deploy.sh: prepara Kodi en doctrina. Lánzalo en una terminal normal: pide la contraseña de sudo de doctrina.
# Uso:  ./deploy.sh [--forzar]    (--forzar: aunque haya algo reproduciéndose)
# Desde otro equipo entra por Tailscale; si se lanza en la propia doctrina, instala directamente.
#
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
HOST="${FAMILIA_HOST:-familia@100.78.177.97}"
SUBSONIC_TAG=v3.0.2
ES=11.0.110
[[ -f "$DIR/.env" || -f "$DIR/.encrypted.env" ]] || { echo "Falta $DIR/.env (copia .env.example)"; exit 1; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/b/addons" "$TMP/sub"
cp "$DIR"/instalar/{instalar.sh,configurar.py} "$TMP/b/"
# El .env en claro si existe; si no, el cifrado con sops (va en claro solo dentro del temporal)
if [[ -f "$DIR/.env" ]]; then cp "$DIR/.env" "$TMP/b/.env"; else (umask 077; sops -d "$DIR/.encrypted.env" > "$TMP/b/.env"); fi
# Tema de pollo_media (Arctic Zephyr Mod), letras de canciones (CU LRC Lyrics) y Trakt (qué se ha visto, para saber qué
# se puede borrar), con sus dependencias, del repositorio oficial de Kodi
python3 -I "$DIR/instalar/repo.py" "$TMP/b/repo" skin.arctic.zephyr.mod script.cu.lrclyrics service.subtitles.subdivx service.subtitles.subtis script.trakt

curl -sfL -m60 "https://api.github.com/repos/warwickh/plugin.audio.subsonic/tarball/$SUBSONIC_TAG" | tar xz -C "$TMP/sub"
A="$TMP/b/addons"
mv "$TMP"/sub/* "$A/plugin.audio.subsonic"
# Copia para la cuenta «mix»: otro id para que tenga ajustes propios (igual que en pollo_media)
cp -r "$A/plugin.audio.subsonic" "$A/plugin.audio.subsonic.mix"
sed -i 's/id="plugin.audio.subsonic" name="Subsonic"/id="plugin.audio.subsonic.mix" name="Subsonic (mix)"/' "$A/plugin.audio.subsonic.mix/addon.xml"
sed -i 's/xbmcaddon.Addon("plugin.audio.subsonic")/xbmcaddon.Addon()/' "$A"/plugin.audio.subsonic.mix/{main,service}.py
curl -sfL -m60 -o "$TMP/es.zip" "https://mirrors.kodi.tv/addons/omega/resource.language.es_es/resource.language.es_es-$ES.zip"
python3 -I -m zipfile -e "$TMP/es.zip" "$A"
# «Pedir pelis y series» vive en el repo cine (github volteret4/cine), clonado al lado de este
PETICIONES="$DIR/../cine/kodi/plugin.video.peticiones"
[[ -d "$PETICIONES" ]] || { echo "Falta $PETICIONES: clona el repo cine al lado de familia_media"; exit 1; }
cp -r "$DIR/kodi/script.familia.voz" "$PETICIONES" "$A/"
rm -rf "$A"/*/.git* "$A"/*/__pycache__ "$TMP"/b/repo/*/__pycache__

if [[ "$(cat /etc/hostname 2>/dev/null)" == doctrina ]]; then
    chmod 700 "$TMP/b"; chmod 600 "$TMP/b/.env"
    sudo bash "$TMP/b/instalar.sh" ${1:+"$1"}
    exit
fi

ssh "$HOST" 'rm -rf ~/.cache/familia_media && mkdir -p -m 700 ~/.cache/familia_media'
tar -C "$TMP/b" -cz . | ssh "$HOST" 'tar -xz -C ~/.cache/familia_media && chmod 600 ~/.cache/familia_media/.env'
estado=0
ssh -t "$HOST" "sudo bash ~/.cache/familia_media/instalar.sh ${1:-}" || estado=$?
ssh "$HOST" 'rm -rf ~/.cache/familia_media'
exit $estado
