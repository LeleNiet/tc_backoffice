#!/bin/bash
# BO-22: Aufräumen der zweiten Kopie, läuft auf dem Überwachungsserver selbst (wöchentlich per Timer),
# weil der Backoffice-Server dort nur anhängen darf. Aufbewahrung wie die erste Ablage.
# Umgebung: RESTIC_REPOSITORY=/srv/restic/office, RESTIC_PASSWORD_FILE
set -euo pipefail
restic forget --group-by host,tags --keep-within-daily 30d --keep-monthly 12 --prune
restic check --read-data-subset=5%
