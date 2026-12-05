#!/usr/bin/env python3
"""Hält in deploy/apps.json für jede App den genauen Commit fest.

Aufruf:
  python3 scripts/pin_apps.py           # Commit jeder App auf den Stand ihres Zweigs heben
  python3 scripts/pin_apps.py --check   # nur prüfen: Form der Liste und vollständiger Commit je App

Apps mit "fest": true werden nie automatisch angehoben:
- frappe und erpnext folgen dem Basis-Image (BASIS_IMAGE in deploy/Containerfile); der Bau bricht ab,
  wenn ihre Commits nicht zu dessen app-revisions.json passen.
- raven, insights und telephony haben keinen Zweig version-16 und werden nur von Hand
  nach Prüfung in der Testumgebung angehoben (Plan, Technik und Betrieb).
"""
import json
import pathlib
import re
import subprocess
import sys

APPS = pathlib.Path(__file__).resolve().parent.parent / "deploy" / "apps.json"
SHA = re.compile(r"^[0-9a-f]{40}$")
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
QUELLE = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
ZWEIG = re.compile(r"^[A-Za-z0-9._-]+$")


def fehler(apps: list) -> list[str]:
    """Alle Verstöße gegen die Form der Liste; leer heißt in Ordnung."""
    out = []
    names = [a.get("name", "") for a in apps]
    if names[:2] != ["frappe", "erpnext"]:
        out.append("frappe und erpnext müssen zuerst stehen")
    if len(set(names)) != len(names):
        out.append("jeder Name nur einmal")
    for a in apps:
        n = a.get("name", "")
        if not NAME.match(n):
            out.append(f"ungültiger Name: {n!r}")
        if not QUELLE.match(a.get("url", "")):
            out.append(f"{n}: Quelle nur https://github.com/<besitzer>/<repo>")
        if not ZWEIG.match(a.get("branch", "")):
            out.append(f"{n}: ungültiger Zweig")
        if not SHA.match(a.get("commit", "")):
            out.append(f"{n}: ohne vollständigen Commit")
    return out


def head(url: str, branch: str) -> str:
    ref = f"refs/heads/{branch}"
    zeilen = subprocess.run(
        ["git", "ls-remote", url, ref],
        check=True, capture_output=True, text=True, timeout=60,
    ).stdout.splitlines()
    treffer = [z.split()[0] for z in zeilen if z.split()[1:] == [ref]]
    if len(treffer) != 1 or not SHA.match(treffer[0]):
        raise SystemExit(f"Zweig {branch} nicht eindeutig gefunden: {url}")
    return treffer[0]


def main() -> int:
    apps = json.loads(APPS.read_text(encoding="utf-8"))
    probleme = fehler(apps)
    if probleme:
        raise SystemExit("deploy/apps.json: " + "; ".join(probleme))
    if "--check" in sys.argv:
        print(f"{len(apps)} Apps mit festem Commit")
        return 0
    for app in apps:
        if app.get("fest") and SHA.match(app.get("commit", "")):
            continue
        neu = head(app["url"], app["branch"])
        if neu != app.get("commit"):
            print(f"{app['name']}: {app.get('commit', '-')[:12]} -> {neu[:12]}")
            app["commit"] = neu
    APPS.write_text(json.dumps(apps, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
