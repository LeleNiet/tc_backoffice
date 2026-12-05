# Gemeinsame Bausteine der Betriebsskripte (BO-21). Wird eingebunden, nicht aufgerufen.
# TC_COMPOSE: Compose-Aufruf der Umgebung. Vorgabe: Entwicklung mit fertigem Image (eigene App aus dem Image).
# Auf den Servern setzt BO-22 hier die Compose-Datei des Servers ein.
TC_SITE=${TC_SITE:-tc.localhost}
TC_COMPOSE=${TC_COMPOSE:-docker compose -f deploy/compose.dev.yaml -f deploy/compose.image.yaml}
TC_PORT=${TC_PORT:-8080}
export TC_SITE TC_PORT
DIENSTE=(backend websocket queue scheduler frontend)

log() { echo "[$(TZ=Europe/Berlin date '+%d.%m. %H:%M:%S')] $*"; }
dc() { $TC_COMPOSE "$@"; }
bench_site() { dc exec -T backend bench --site "$TC_SITE" "$@"; }

# Startet die Dienste mit dem genannten Image (der Wechsel tauscht nur die Container, Daten bleiben).
starten() { TC_IMAGE="$1" dc up -d --wait "${DIENSTE[@]}"; }

aktuelles_image() {
  local id
  id=$(dc ps -q backend)
  [ -n "$id" ] || { echo ""; return; }
  docker inspect -f '{{.Config.Image}}' "$id"
}

# Meldung in Raven über die laufende Site; scheitert sie, bleibt es beim Protokoll.
raven() {
  local kwargs
  kwargs=$(python3 -c 'import json, sys; print(json.dumps({"text": sys.argv[1]}))' "$1")
  bench_site execute tc_backoffice.betrieb.melden.raven --kwargs "$kwargs" || log "Raven nicht erreichbar: $1"
}

rauchtest() {
  local schreiben=$1
  bench_site execute tc_backoffice.betrieb.rauchtest.ausfuehren --kwargs "{\"schreiben\": $schreiben}" \
    && "$(dirname "${BASH_SOURCE[0]}")/rauchtest_http.sh"
}
