#!/usr/bin/env bash
#
# instalar_panel.sh: corre EN doctrina como familia. Carga en Home Assistant el panel «Tele» (Kodi, Orange,
# Cine de Adultos, cámara del garaje y selector de Enanos) con su input_select y sus automatizaciones.
# Se puede repetir. Si HA no acepta la configuración, la deja como estaba.
#
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
HASS="${HASS_CONTENEDOR:-homeassistant}"
URL="${HASS_URL:-http://127.0.0.1:8123}"
ENV_MATTER="${ENV_MATTER:-$HOME/contenedores/matter/.env}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
en_ha() { docker exec -i "$HASS" sh -c "$1"; }

en_ha 'cp /config/configuration.yaml /config/configuration.yaml.antes_panel'
for f in familia_enanos familia_panel_auto; do
    en_ha "cat /config/$f.yaml 2>/dev/null || true" > "$TMP/$f.antes"
    en_ha "cat > /config/$f.yaml" < "$DIR/$f.yaml"
done
en_ha "grep -q '^input_select:' /config/configuration.yaml || printf '\ninput_select: !include familia_enanos.yaml\n' >> /config/configuration.yaml"
en_ha "grep -q '^automation panel:' /config/configuration.yaml || printf '\nautomation panel: !include familia_panel_auto.yaml\n' >> /config/configuration.yaml"
if ! en_ha 'grep -q "^input_select: !include familia_enanos.yaml" /config/configuration.yaml'; then
    echo "configuration.yaml ya tiene otro input_select: añade el de familia_enanos.yaml a mano."
fi
if ! en_ha 'python3 -m homeassistant --script check_config -c /config' > "$TMP/check" 2>&1 || grep -qiE 'failed config|invalid config' "$TMP/check"; then
    cat "$TMP/check"
    en_ha 'cp /config/configuration.yaml.antes_panel /config/configuration.yaml'
    for f in familia_enanos familia_panel_auto; do
        if [[ -s "$TMP/$f.antes" ]]; then en_ha "cat > /config/$f.yaml" < "$TMP/$f.antes"; else en_ha "rm -f /config/$f.yaml"; fi
    done
    echo "HA no acepta la configuración: la he dejado como estaba."; exit 1
fi
TOKEN="$(sed -n 's/^HASS_TOKEN=//p' "$ENV_MATTER")"
ha_api() { curl -sf -m30 -o /dev/null -X POST -H @- "$URL/api/services/$1" -d "${2:-{\}}" <<< "Authorization: Bearer $TOKEN"; }
ha_api input_select/reload
ha_api automation/reload
sleep 2
ha_api automation/trigger '{"entity_id":"automation.panel_opciones_de_enanos","skip_condition":true}'
en_ha 'cat > /tmp/subir_panel.py' < "$DIR/subir_panel.py"
TOKEN="$TOKEN" python3 -c 'import json,os,sys; print(json.dumps({"url":sys.argv[1],"token":os.environ["TOKEN"],"config":json.load(open(sys.argv[2]))}))' \
    "$URL" "$DIR/panel.json" | en_ha 'python3 /tmp/subir_panel.py; rm -f /tmp/subir_panel.py'
