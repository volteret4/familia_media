#!/usr/bin/env bash
#
# instalar_camara.sh: corre EN doctrina como familia. Escribe para Kodi (script.familia.voz) las direcciones de la
# cámara Reolink con las credenciales que ya tiene la integración Reolink de Home Assistant: así no se guardan
# en otro sitio a mano. Repetirlo si se cambia la contraseña de la cámara en HA.
# Carga también en HA la automatización que saca el recuadro al ver a alguien (familia_camara.yaml).
# Si HA no acepta la configuración, la deja como estaba.
#
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
URL="${HASS_URL:-http://127.0.0.1:8123}"
ENV_MATTER="${ENV_MATTER:-$HOME/contenedores/matter/.env}"
HASS="${HASS_CONTENEDOR:-homeassistant}"
DESTINO="${DESTINO:-$HOME/.kodi/userdata/addon_data/script.familia.voz/camara.json}"
mkdir -p "$(dirname "$DESTINO")"
umask 077
docker exec -i "$HASS" python3 - > "$DESTINO.tmp" <<'PY'
import json
from urllib.parse import quote
entradas = json.load(open("/config/.storage/core.config_entries"))["data"]["entries"]
reolink = [e["data"] for e in entradas if e["domain"] == "reolink"]
if not reolink:
    raise SystemExit("No hay ninguna cámara en la integración Reolink de HA")
c = reolink[0]
u, p, h = quote(c["username"], safe=""), quote(c["password"], safe=""), c["host"]
print(json.dumps({
    "principal": f"rtsp://{u}:{p}@{h}:554/h264Preview_01_main",   # pantalla completa, con sonido
    "pequeno": f"rtsp://{u}:{p}@{h}:554/h264Preview_01_sub",      # recuadro
    "foto": f"https://{h}/cgi-bin/api.cgi?cmd=Snap&channel=0&rs=familia&user={u}&password={p}&width=640&height=480",
}))
PY
mv "$DESTINO.tmp" "$DESTINO"
echo "Cámara configurada para Kodi en $DESTINO"

en_ha() { docker exec -i "$HASS" sh -c "$1"; }
en_ha 'cp /config/configuration.yaml /config/configuration.yaml.antes_camara'
en_ha 'cat /config/familia_camara.yaml 2>/dev/null || true' > "$DESTINO.antes"
en_ha 'cat > /config/familia_camara.yaml' < "$DIR/familia_camara.yaml"
en_ha "grep -q '^automation camara:' /config/configuration.yaml || printf '\nautomation camara: !include familia_camara.yaml\n' >> /config/configuration.yaml"
if ! en_ha 'python3 -m homeassistant --script check_config -c /config' > "$DESTINO.check" 2>&1 || grep -qiE 'failed config|invalid config' "$DESTINO.check"; then
    cat "$DESTINO.check"
    en_ha 'cp /config/configuration.yaml.antes_camara /config/configuration.yaml'
    if [[ -s "$DESTINO.antes" ]]; then en_ha 'cat > /config/familia_camara.yaml' < "$DESTINO.antes"; else en_ha 'rm -f /config/familia_camara.yaml'; fi
    rm -f "$DESTINO.antes" "$DESTINO.check"
    echo "HA no acepta la automatización: la he dejado como estaba."; exit 1
fi
rm -f "$DESTINO.antes" "$DESTINO.check"
TOKEN="$(sed -n 's/^HASS_TOKEN=//p' "$ENV_MATTER")"
curl -sf -m30 -o /dev/null -X POST -H @- "$URL/api/services/automation/reload" <<< "Authorization: Bearer $TOKEN"
echo "Cargada la automatización: recuadro en Kodi al ver a alguien."
