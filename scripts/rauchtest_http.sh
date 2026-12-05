#!/bin/bash
# Rauchtest von außen (BO-21): Antwortet die Site über den Webserver, und gelingt die Anmeldung?
# Die Anmeldung wird nur geprüft, wenn TC_RAUCHTEST_BENUTZER und TC_RAUCHTEST_PASSWORT gesetzt sind
# (Prüfumgebung: Administrator; Produktion: eigenes Konto ohne Rechte aus dem Geheimnisspeicher).
set -euo pipefail
URL=${TC_URL:-http://127.0.0.1:${TC_PORT:-8080}}
SITE=${TC_SITE:-tc.localhost}
holen() { curl -fsS --max-time 30 -H "Host: $SITE" "$@"; }

for versuch in $(seq 1 30); do
  if holen "$URL/api/method/ping" 2>/dev/null | grep -q '"pong"'; then break; fi
  [ "$versuch" = 30 ] && { echo "Rauchtest HTTP: Site antwortet nicht unter $URL" >&2; exit 1; }
  sleep 2
done
echo "Rauchtest HTTP ping: ok"
holen -o /dev/null "$URL/login"
echo "Rauchtest HTTP Anmeldeseite: ok"

if [ -n "${TC_RAUCHTEST_BENUTZER:-}" ] && [ -n "${TC_RAUCHTEST_PASSWORT:-}" ]; then
  kekse=$(mktemp)
  trap 'rm -f "$kekse"' EXIT
  holen -c "$kekse" -o /dev/null --data-urlencode "usr=$TC_RAUCHTEST_BENUTZER" \
    --data-urlencode "pwd=$TC_RAUCHTEST_PASSWORT" "$URL/api/method/login"
  holen -b "$kekse" "$URL/api/method/frappe.auth.get_logged_user" | grep -q "\"$TC_RAUCHTEST_BENUTZER\"" \
    || { echo "Rauchtest HTTP: Anmeldung gelingt nicht" >&2; exit 1; }
  echo "Rauchtest HTTP Anmeldung: ok"
fi
