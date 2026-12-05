#!/bin/bash
# Fingerabdruck eines Images (BO-21, „Image baut zweimal gleich“): Prüfsumme über alles, was das Verhalten
# bestimmt: Commits der Apps, Python-Pakete, Quellen und gebaute Oberflächen der Apps.
# Nicht enthalten ist, was jeder Bau zufällig anders schreibt, ohne dass sich etwas ändert:
# Bytecode (*.pyc), Quellkarten (*.map, sie nennen zufällige Bauordner) und daraus abgeleitet
# der Prüfwert im Dateinamen gebauter Dateien (name.ABCD1234.css) samt Verweis auf die Quellkarte.
# Aufruf: scripts/fingerabdruck.sh <Image>   Ausgabe: Teilsummen und Gesamtsumme
set -euo pipefail
BILD=${1:?Image fehlt}
PRUEFER=$(cat <<'PY'
import hashlib, json, os, re, subprocess, sys
os.chdir("/home/frappe/frappe-bench")
PRUEFWERT = re.compile(r"\.[A-Z0-9]{8}(?=\.(?:css|js)\b)")
KARTE = re.compile(rb"\n?/[*/]# sourceMappingURL=[^\n]*")

def summe(zeilen):
    return hashlib.sha256("\n".join(zeilen).encode()).hexdigest()[:16]

def dateien(wurzel, folgen=False):
    out = []
    for pfad, ordner, namen in os.walk(wurzel, followlinks=folgen):
        ordner[:] = sorted(o for o in ordner if o not in ("__pycache__", "node_modules", ".git"))
        for n in sorted(namen):
            if n.endswith((".pyc", ".map")):
                continue
            voll = os.path.join(pfad, n)
            if not os.path.isfile(voll):
                continue
            inhalt = open(voll, "rb").read()
            if n.endswith((".css", ".js")):
                inhalt = KARTE.sub(b"", inhalt)
            if n in ("assets.json", "assets-rtl.json"):
                inhalt = PRUEFWERT.sub("", inhalt.decode()).encode()
            out.append(f"{hashlib.sha256(inhalt).hexdigest()}  {PRUEFWERT.sub('', voll)}")
    return sorted(out)

teile = {
    "revisionen": summe([json.dumps(json.load(open("app-revisions.json")), sort_keys=True)]),
    "python-pakete": summe(sorted(
        z for z in subprocess.run(["env/bin/python", "-m", "pip", "freeze", "--all"], capture_output=True, text=True).stdout.splitlines()
        if not z.startswith(("#", "-e ")) and " @ " not in z
    )),
    "quellen": summe(dateien("apps")),
    "oberflaechen": summe(dateien("assets", folgen=True)),
    "apps.txt": summe(open("sites/apps.txt").read().split()),
}
for name, wert in teile.items():
    print(f"{name:<14} {wert}")
print(f"{'gesamt':<14} {summe(list(teile.values()))}")
PY
)
docker run --rm -i --entrypoint /home/frappe/frappe-bench/env/bin/python "$BILD" - <<<"$PRUEFER"
