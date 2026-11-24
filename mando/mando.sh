#!/usr/bin/env bash
# mando.sh: corre EN doctrina con sudo. Prepara el mando USB (G10S). No para Kodi. Se puede repetir.
#   sudo mando.sh          instala
#   sudo mando.sh probar   enseña qué manda cada tecla
#   sudo mando.sh voz      botón de voz sin Google: reconocedor local + servicio (solo si el mando tiene micrófono)
#   sudo mando.sh sin-voz  lo quita
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecútalo con sudo"; exit 1; }
DIR="$(cd "$(dirname "$0")" && pwd)"
[[ "${1:-}" == probar ]] && exec python3 "$DIR/probar.py"
USUARIO=familia
if [[ "${1:-}" == voz ]]; then
    W="$DIR/whisper"
    (( $(df --output=avail -BG / | tail -1 | tr -dc 0-9) >= 5 )) || { echo "Hacen falta 5 GB libres en /"; exit 1; }
    runuser -u "$USUARIO" -- mkdir -p "$W/data"
    runuser -u "$USUARIO" -- docker compose --project-directory "$W" up -d
    echo "Esperando al reconocedor (la primera vez baja unos 500 MB)…"
    for _ in $(seq 1 120); do docker logs familia-whisper 2>&1 | grep -q Ready && break; sleep 5; done
    docker logs familia-whisper 2>&1 | grep -q Ready || { docker logs --tail 20 familia-whisper; echo "No arranca"; exit 1; }
    install -m644 "$DIR/familia-voz-mando.service" /etc/systemd/system/
    systemctl daemon-reload
    systemctl enable familia-voz-mando
    systemctl restart familia-voz-mando
    sleep 4; journalctl -u familia-voz-mando -n 5 --no-pager -o cat
    exit 0
elif [[ "${1:-}" == sin-voz ]]; then
    systemctl disable --now familia-voz-mando || true
    rm -f /etc/systemd/system/familia-voz-mando.service; systemctl daemon-reload
    runuser -u "$USUARIO" -- docker compose --project-directory "$DIR/whisper" down
    exit 0
fi
MAPAS=/home/$USUARIO/.kodi/userdata/keymaps
leer() { sed -n "s/^$1=//p" "$DIR/../.env" | head -1; }

install -m644 "$DIR/70-power-switch.rules" /etc/udev/rules.d/
udevadm control --reload
udevadm trigger --subsystem-match=input --action=change
udevadm settle
install -d -o "$USUARIO" -g "$USUARIO" "$MAPAS"
install -m644 -o "$USUARIO" -g "$USUARIO" "$DIR/mando.xml" "$MAPAS/"
curl -fs -m8 -K <(printf 'user = "%s:%s"\n' "$(leer KODI_USER)" "$(leer KODI_PASS)") -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"Input.ExecuteAction","params":{"action":"reloadkeymaps"}}' http://127.0.0.1:8080/jsonrpc | grep -q '"OK"' && echo "Kodi: teclas recargadas" || echo "Kodi no ha contestado: reinícialo para cargar las teclas"

# logind se queda con los aparatos que ya tenía abiertos: lo seguro es enchufar el receptor después.
for e in /sys/class/input/event*; do
    [[ "$(readlink -f "$e")" == */usb* ]] || continue
    if udevadm info -q property --property=CURRENT_TAGS --value "$e" | grep -q ':power-switch:'; then
        echo "OJO: ${e##*/} todavía puede apagar doctrina"
    else
        echo "${e##*/}: no apaga doctrina"
    fi
done
echo "Ahora desenchufa y vuelve a enchufar el receptor del mando."
