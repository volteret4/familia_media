#!/usr/bin/env bash
#
# instalar.sh: corre EN doctrina con sudo; lo lanza deploy.sh. Se puede repetir.
# Para SDDM (y con él Kodi), hace copia de ~/.kodi, aplica la configuración y lo vuelve a arrancar.
# Pase lo que pase, al salir SDDM se arranca de nuevo.
#
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecútalo con sudo"; exit 1; }

DIR="$(cd "$(dirname "$0")" && pwd)"
USUARIO=familia
CASA=/home/$USUARIO
KODI=$CASA/.kodi
leer() { sed -n "s/^$1=//p" "$DIR/.env" | head -1; }
KODI_USER="$(leer KODI_USER)"; KODI_PASS="$(leer KODI_PASS)"
rpc() { curl -s -m8 -u "$KODI_USER:$KODI_PASS" -H 'Content-Type: application/json' -d "$1" http://127.0.0.1:8080/jsonrpc; }
log() { printf '\n==> %s\n' "$*"; }

mountpoint -q /mnt/NFS || { echo "/mnt/NFS no está montado"; exit 1; }
if [[ "${1:-}" != --forzar ]] && rpc '{"jsonrpc":"2.0","id":1,"method":"Player.GetActivePlayers"}' | grep -q playerid; then
    echo "Están viendo algo en Kodi. Espera, o repite con --forzar."; exit 1
fi

log "Parando Kodi"
trap 'systemctl start sddm' EXIT
systemctl stop sddm
for _ in $(seq 1 20); do pgrep -u "$USUARIO" -x kodi.bin >/dev/null || break; sleep 1; done
pgrep -u "$USUARIO" -x kodi.bin >/dev/null && { echo "Kodi no se ha cerrado"; exit 1; }

COPIA="$CASA/kodi-antes-$(date +%Y%m%d-%H%M%S).tar.gz"
log "Copia de seguridad: $COPIA"
runuser -u "$USUARIO" -- tar -C "$CASA" -czf "$COPIA" .kodi
chmod 600 "$COPIA"

log "Addons"
for a in plugin.audio.subsonic plugin.audio.subsonic.mix resource.language.es_es script.familia.voz plugin.video.peticiones; do
    rm -rf "${KODI:?}/addons/$a"
    cp -r "$DIR/addons/$a" "$KODI/addons/$a"
    chown -R "$USUARIO:$USUARIO" "$KODI/addons/$a"
done

log "Tema y addons del repositorio de Kodi (solo los que faltan: los demás los actualiza Kodi)"
for d in "$DIR"/repo/*/; do
    a=$(basename "$d")
    [[ -e "$KODI/addons/$a" || -e "/usr/share/kodi/addons/$a" ]] && continue
    cp -r "$d" "$KODI/addons/$a"
    chown -R "$USUARIO:$USUARIO" "$KODI/addons/$a"
    echo "  $a"
done

log "Perfiles, fuentes, ajustes, Navidrome y menú del tema"
chown -R "$USUARIO:$USUARIO" "$DIR"
runuser -u "$USUARIO" -- python3 "$DIR/configurar.py" "$KODI" "$DIR/.env"

log "Arranque: Kodi siempre, también si se cierra"
install -d /etc/sddm.conf.d
printf '[Autologin]\nUser=%s\nSession=kodi\nRelogin=true\n' "$USUARIO" > /etc/sddm.conf.d/autologin.conf
usermod -aG uucp "$USUARIO"  # puerto serie del adaptador USB-CEC

log "Arrancando Kodi"
systemctl start sddm
trap - EXIT
for _ in $(seq 1 40); do rpc '{"jsonrpc":"2.0","id":1,"method":"JSONRPC.Ping"}' | grep -q pong && break; sleep 2; done
rpc '{"jsonrpc":"2.0","id":1,"method":"JSONRPC.Ping"}' | grep -q pong || { echo "Kodi no responde. Para volver atrás: ver README."; exit 1; }
# Sin VideoLibrary.Scan: Kodi ya busca al arrancar, y pedirlo otra vez cancela la búsqueda en marcha
log "Listo. Perfil activo:"
rpc '{"jsonrpc":"2.0","id":1,"method":"Profiles.GetCurrentProfile"}'; echo
