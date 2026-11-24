#!/usr/bin/env bash
# escanear.sh: corre EN doctrina. Busca títulos nuevos en el perfil activo de Kodi y dice cuántos hay.
# Si ya está buscando, solo espera: pedirlo dos veces cancela la búsqueda.
set -euo pipefail
ENV="$(cd "$(dirname "$0")" && pwd)/.env"
leer() { sed -n "s/^$1=//p" "$ENV" | head -1; }
CRED="user = \"$(leer KODI_USER):$(leer KODI_PASS)\""
rpc() { curl -s -m15 -K <(printf '%s\n' "$CRED") -H 'Content-Type: application/json' -d "$1" http://127.0.0.1:8080/jsonrpc; }
buscando() { rpc '{"jsonrpc":"2.0","id":1,"method":"XBMC.GetInfoBooleans","params":{"booleans":["Library.IsScanningVideo"]}}' | grep -q 'true'; }
total() { rpc "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"VideoLibrary.$1\",\"params\":{\"limits\":{\"end\":1}}}" | grep -o '"total":[0-9]*' | cut -d: -f2; }
buscando || { rpc '{"jsonrpc":"2.0","id":1,"method":"VideoLibrary.Scan"}' >/dev/null; sleep 5; }
echo "Buscando…"
for _ in $(seq 1 180); do buscando || break; sleep 5; done
echo "Películas: $(total GetMovies) · Series: $(total GetTVShows) · Capítulos: $(total GetEpisodes)"
