#!/usr/bin/env python3
"""Hält in deploy/apps.json für jede App den genauen Commit fest.

Aufruf:
  python3 scripts/pin_apps.py           # Commit jeder App auf den Stand ihres Zweigs heben
  python3 scripts/pin_apps.py --check   # nur prüfen: jede App hat einen vollständigen Commit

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


def head(url: str, branch: str) -> str:
    out = subprocess.run(
        ["git", "ls-remote", "--heads", url, branch],
        check=True, capture_output=True, text=True, timeout=60,
    ).stdout.split()
    if not out or not SHA.match(out[0]):
        raise SystemExit(f"Zweig {branch} nicht gefunden: {url}")
    return out[0]


def main() -> int:
    apps = json.loads(APPS.read_text(encoding="utf-8"))
    names = [a["name"] for a in apps]
    if names[0] != "frappe" or len(set(names)) != len(names):
        raise SystemExit("frappe muss zuerst stehen, jeder Name nur einmal")
    if "--check" in sys.argv:
        bad = [a["name"] for a in apps if not SHA.match(a.get("commit", ""))]
        if bad:
            raise SystemExit("ohne vollständigen Commit: " + ", ".join(bad))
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
