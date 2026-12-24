#!/usr/bin/env bash
#
# instalar_voz.sh: corre EN doctrina como familia. Genera los scripts de voz y los carga en Home Assistant.
# Uso:  ./instalar_voz.sh            genera, instala y deja un repaso cada hora
#       ./instalar_voz.sh --repaso   solo actúa si ha cambiado la lista (lo usa el temporizador)
# Si HA no acepta la configuración, la deja como estaba. Sin el disco conectado no hace nada.
# Los títulos que desaparecen del disco se borran también del registro de HA (nunca las órdenes fijas).
#
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
HASS="${HASS_CONTENEDOR:-homeassistant}"
URL="${HASS_URL:-http://127.0.0.1:8123}"
ENV_MATTER="${ENV_MATTER:-$HOME/contenedores/matter/.env}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
en_ha() { docker exec -i "$HASS" sh -c "$1"; }

DISCO="${DISCO:-/mnt/NFS}"
mountpoint -q "$DISCO" || { echo "$DISCO no está conectado: no toco nada."; exit 0; }
python3 "$DIR/generar.py" ${ENANOS:+"$ENANOS"} > "$TMP/familia_voz.yaml"
en_ha 'cat /config/familia_voz.yaml 2>/dev/null || true' > "$TMP/actual.yaml"
mountpoint -q "$DISCO" || { echo "$DISCO se ha desconectado: no toco nada."; exit 0; }

# Títulos (peli o serie, también las de Adultos) que estaban y ya no están; los que no se pudieron borrar siguen pendientes
ESTADO="${XDG_STATE_HOME:-$HOME/.local/state}/familia_voz"; mkdir -p "$ESTADO"; touch "$ESTADO/pendientes"
python3 - "$TMP/actual.yaml" "$TMP/familia_voz.yaml" "$ESTADO/pendientes" > "$TMP/pendientes" <<'PY'
import json, sys
def lee(p):
    t = open(p).read()
    return json.loads(t.split("\n", 1)[1]) if t.strip() else {}
def titulos(d):
    return {k for k, v in d.items() if v["sequence"][0]["data"].get("params", {}).get("orden") in ("pelicula", "serie", "adulto")}
antes, ahora = lee(sys.argv[1]), lee(sys.argv[2])
print(*sorted((titulos(antes) | set(open(sys.argv[3]).read().split())) - set(ahora)), sep="\n")
PY
cp "$TMP/pendientes" "$ESTADO/pendientes"
TOKEN="$(sed -n 's/^HASS_TOKEN=//p' "$ENV_MATTER")"
limpiar() {
    grep -q . "$ESTADO/pendientes" || return 0
    { printf '%s\n' "$TOKEN"; cat "$ESTADO/pendientes"; } | python3 -c 'import json,sys; t,*i=sys.stdin.read().split(); print(json.dumps({"url":"http://127.0.0.1:8123","token":t,"ids":i}))' > "$TMP/pedido"
    en_ha 'cat > /tmp/limpiar_voz.py' < "$DIR/limpiar.py"
    en_ha 'python3 /tmp/limpiar_voz.py' < "$TMP/pedido" > "$TMP/quedan" && cp "$TMP/quedan" "$ESTADO/pendientes" || echo "No he podido limpiar; se reintenta en el próximo repaso."
}
if [[ "${1:-}" == --repaso ]] && cmp -s "$TMP/familia_voz.yaml" "$TMP/actual.yaml"; then limpiar; exit 0; fi

for id in $(python3 -c 'import json,sys; print(*json.loads(open(sys.argv[1]).read().split("\n",1)[1]))' "$TMP/familia_voz.yaml"); do
    if en_ha "grep -q '^$id:' /config/scripts.yaml"; then
        echo "Borra antes en HA el script de prueba script.$id (el nuevo usa el mismo ID)."; exit 1
    fi
done

en_ha 'cp /config/configuration.yaml /config/configuration.yaml.antes_voz'
en_ha 'cat > /config/familia_voz.yaml' < "$TMP/familia_voz.yaml"
en_ha "grep -q '^script familia:' /config/configuration.yaml || printf '\nscript familia: !include familia_voz.yaml\n' >> /config/configuration.yaml"
if ! en_ha 'python3 -m homeassistant --script check_config -c /config' > "$TMP/check" 2>&1 || grep -qiE 'failed config|invalid config' "$TMP/check"; then
    cat "$TMP/check"
    en_ha 'cp /config/configuration.yaml.antes_voz /config/configuration.yaml'
    if [[ -s "$TMP/actual.yaml" ]]; then en_ha 'cat > /config/familia_voz.yaml' < "$TMP/actual.yaml"; else en_ha 'rm -f /config/familia_voz.yaml'; fi
    echo "HA no acepta la configuración: la he dejado como estaba."; exit 1
fi

curl -sf -m30 -o /dev/null -X POST -H @- "$URL/api/services/script/reload" <<< "Authorization: Bearer $TOKEN"
sleep 3; limpiar
echo "Scripts cargados: $(grep -c '"alias"' "$TMP/familia_voz.yaml")"

if [[ "${1:-}" != --repaso && -z "${SIN_TEMPORIZADOR:-}" ]]; then
    U="$HOME/.config/systemd/user"; mkdir -p "$U"
    printf '[Unit]\nDescription=Repasa los títulos que se piden por voz\n[Service]\nType=oneshot\nExecStart=%s --repaso\n' "$DIR/instalar_voz.sh" > "$U/familia-voz.service"
    printf '[Unit]\nDescription=Repaso de títulos cada hora\n[Timer]\nOnCalendar=hourly\nPersistent=true\n[Install]\nWantedBy=timers.target\n' > "$U/familia-voz.timer"
    systemctl --user daemon-reload && systemctl --user enable --now familia-voz.timer
fi
