#!/usr/bin/env bash
#
# instalar_tele.sh: corre EN doctrina como familia. Carga en Home Assistant los scripts «Kodi» (script.google_tele), «Orange» (script.google_orange) y tele_entrada.
# Uso:  ./instalar_tele.sh [N]   N = entrada HDMI de la tele donde está doctrina (por defecto TELE_HDMI o 1)
# Se puede repetir. Si HA no acepta la configuración, la deja como estaba.
#
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
HASS="${HASS_CONTENEDOR:-homeassistant}"
URL="${HASS_URL:-http://127.0.0.1:8123}"
ENV_MATTER="${ENV_MATTER:-$HOME/contenedores/matter/.env}"
HDMI="${1:-${TELE_HDMI:-1}}"
[[ "$HDMI" =~ ^[1-4]$ ]] || { echo "La entrada HDMI tiene que ser un número del 1 al 4"; exit 1; }
en_ha() { docker exec -i "$HASS" sh -c "$1"; }

en_ha 'cp /config/configuration.yaml /config/configuration.yaml.antes_tele'
en_ha 'cat /config/familia_tele.yaml 2>/dev/null || true' > /tmp/familia_tele.antes.$$
sed "s/HDMI_DOCTRINA/$HDMI/" "$DIR/familia_tele.yaml" | en_ha 'cat > /config/familia_tele.yaml'
en_ha "grep -q '^script tele:' /config/configuration.yaml || printf '\nscript tele: !include familia_tele.yaml\n' >> /config/configuration.yaml"
for f in familia_tele_texto familia_tele_auto; do
    en_ha "cat /config/$f.yaml 2>/dev/null || true" > /tmp/$f.antes.$$
    en_ha "cat > /config/$f.yaml" < "$DIR/$f.yaml"
done
en_ha "grep -q '^input_text:' /config/configuration.yaml || printf '\ninput_text: !include familia_tele_texto.yaml\n' >> /config/configuration.yaml"
en_ha "grep -q '^automation tele:' /config/configuration.yaml || printf '\nautomation tele: !include familia_tele_auto.yaml\n' >> /config/configuration.yaml"
if ! en_ha 'python3 -m homeassistant --script check_config -c /config' > /tmp/familia_tele.check.$$ 2>&1 || grep -qiE 'failed config|invalid config' /tmp/familia_tele.check.$$; then
    cat /tmp/familia_tele.check.$$
    en_ha 'cp /config/configuration.yaml.antes_tele /config/configuration.yaml'
    if [[ -s /tmp/familia_tele.antes.$$ ]]; then en_ha 'cat > /config/familia_tele.yaml' < /tmp/familia_tele.antes.$$; else en_ha 'rm -f /config/familia_tele.yaml'; fi
    for f in familia_tele_texto familia_tele_auto; do
        if [[ -s /tmp/$f.antes.$$ ]]; then en_ha "cat > /config/$f.yaml" < /tmp/$f.antes.$$; else en_ha "rm -f /config/$f.yaml"; fi
    done
    rm -f /tmp/familia_tele*.$$
    echo "HA no acepta la configuración: la he dejado como estaba."; exit 1
fi
rm -f /tmp/familia_tele*.$$
TOKEN="$(sed -n 's/^HASS_TOKEN=//p' "$ENV_MATTER")"
for s in input_text automation script; do
    curl -sf -m30 -o /dev/null -X POST -H @- "$URL/api/services/$s/reload" <<< "Authorization: Bearer $TOKEN"
done
echo "Cargados script.google_tele (Kodi, HDMI $HDMI), script.google_orange (Orange, HDMI 1) y script.tele_entrada."
if ! curl -sf -m10 -H @- "$URL/api/states" <<< "Authorization: Bearer $TOKEN" | grep -q '"remote\.'; then
    echo "Falta emparejar la tele: Ajustes → Dispositivos y servicios → Añadir integración → Android TV Remote."
fi
