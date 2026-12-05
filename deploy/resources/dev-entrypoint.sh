#!/bin/bash
# Nur lokal: bindet die eingehängte App tc_backoffice ohne Netz und ohne Bau ein
# (Pfad-Datei statt pip install -e, Verweis für die Oberflächendateien), dann wie gewohnt weiter.
set -e
BENCH=/home/frappe/frappe-bench
APP="$BENCH/apps/tc_backoffice"
if [ -d "$APP/tc_backoffice" ]; then
  SITE_PACKAGES=$("$BENCH/env/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
  echo "$APP" > "$SITE_PACKAGES/tc_backoffice.pth"
  mkdir -p "$BENCH/assets"
  ln -sfn "$APP/tc_backoffice/public" "$BENCH/assets/tc_backoffice"
fi
exec /usr/local/bin/entrypoint.sh "$@"
