#!/usr/bin/env python3
"""Hält in deploy/apps.json für jede App den genauen Commit fest.

Aufruf:
  python3 scripts/pin_apps.py           # Commit jeder App auf den Stand ihres Zweigs heben
  python3 scripts/pin_apps.py --check   # nur prüfen: Form der Liste und vollständiger Commit je App
  python3 scripts/pin_apps.py --basis [vX.Y.Z]
        # Basis-Image (frappe/erpnext) auf den neuesten Tag v16.x.y oder den genannten heben und die
        # Commits von frappe und erpnext aus dessen app-revisions.json übernehmen (braucht Docker)
  python3 scripts/pin_apps.py --feste-melden
        # nichts ändern, nur nennen, welche feste App (raven, insights, telephony) einen neueren Stand hat
  Mit --bericht <datei> steht jede Änderung zusätzlich als JSON in der Datei (für den nächtlichen Lauf).

Apps mit "fest": true werden nie automatisch angehoben:
- frappe und erpnext folgen dem Basis-Image (BASIS_IMAGE in deploy/Containerfile); der Bau bricht ab,
  wenn ihre Commits nicht zu dessen app-revisions.json passen.
- raven, insights und telephony haben keinen Zweig version-16 und werden nur von Hand
  nach Prüfung in der Testumgebung angehoben (Plan, Technik und Betrieb).
"""
import json
import pathlib
import urllib.request
import re
import subprocess
import sys

APPS = pathlib.Path(__file__).resolve().parent.parent / "deploy" / "apps.json"
SHA = re.compile(r"^[0-9a-f]{40}$")
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
QUELLE = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
ZWEIG = re.compile(r"^[A-Za-z0-9._-]+$")
CONTAINERFILE = APPS.parent / "Containerfile"
BASIS_ZEILE = re.compile(r"^ARG BASIS_IMAGE=(frappe/erpnext):(v\d+\.\d+\.\d+)@(sha256:[0-9a-f]{64})$", re.M)
HAUPTVERSION = "v16"
TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
HUB = "https://hub.docker.com/v2/repositories/frappe/erpnext/tags?page_size=100&name="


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


def basis_lesen(text: str) -> tuple[str, str]:
    """Tag und Digest des Basis-Images aus dem Containerfile."""
    treffer = BASIS_ZEILE.search(text)
    if not treffer:
        raise SystemExit("deploy/Containerfile: ARG BASIS_IMAGE=frappe/erpnext:<tag>@<digest> fehlt")
    return treffer.group(2), treffer.group(3)


def basis_setzen(text: str, tag: str, digest: str) -> str:
    if not TAG.match(tag) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise SystemExit(f"ungültiges Basis-Image {tag}@{digest}")
    return BASIS_ZEILE.sub(f"ARG BASIS_IMAGE=frappe/erpnext:{tag}@{digest}", text, count=1)


def _version(tag: str) -> tuple[int, int, int]:
    return tuple(int(x) for x in TAG.match(tag).groups())


def neuester_tag(eintraege: list[dict], gewuenscht: str | None = None) -> tuple[str, str]:
    """Höchster Tag der Hauptversion (oder der gewünschte) mit Digest aus der Antwort von Docker Hub."""
    kandidaten = {
        e["name"]: e["digest"]
        for e in eintraege
        if TAG.match(e.get("name", "")) and e["name"].startswith(HAUPTVERSION + ".") and e.get("digest")
    }
    if gewuenscht:
        if gewuenscht not in kandidaten:
            raise SystemExit(f"Tag {gewuenscht} nicht gefunden")
        return gewuenscht, kandidaten[gewuenscht]
    if not kandidaten:
        raise SystemExit(f"kein Tag {HAUPTVERSION}.x.y gefunden")
    tag = max(kandidaten, key=_version)
    return tag, kandidaten[tag]


def hub_tags() -> list[dict]:
    with urllib.request.urlopen(HUB + HAUPTVERSION + ".", timeout=60) as antwort:
        return json.load(antwort)["results"]


def revisionen(bild: str) -> dict:
    """app-revisions.json des Basis-Images (Commits von frappe und erpnext)."""
    lauf = subprocess.run(
        ["docker", "run", "--rm", "--pull", "missing", "--entrypoint", "cat", bild,
         "/home/frappe/frappe-bench/app-revisions.json"],
        capture_output=True, text=True, timeout=1800,
    )
    if lauf.returncode != 0:
        # Erst die Images ab v16.62.0 tragen app-revisions.json; ältere lassen sich nicht festschreiben.
        raise SystemExit(f"{bild} nennt keine Commits (app-revisions.json fehlt)")
    return json.loads(lauf.stdout)


def basis_anheben(apps: list, gewuenscht: str | None) -> list[dict]:
    text = CONTAINERFILE.read_text(encoding="utf-8")
    alt_tag, alt_digest = basis_lesen(text)
    tag, digest = neuester_tag(hub_tags(), gewuenscht)
    if not gewuenscht and _version(tag) <= _version(alt_tag):
        return []
    aenderungen = []
    if (tag, digest) != (alt_tag, alt_digest):
        aenderungen.append({"name": "Basis-Image", "alt": alt_tag, "neu": tag})
        CONTAINERFILE.write_text(basis_setzen(text, tag, digest), encoding="utf-8")
    rev = revisionen(f"frappe/erpnext:{tag}@{digest}")
    for app in apps:
        if app["name"] in ("frappe", "erpnext"):
            neu = rev.get(app["name"], "")
            if not SHA.match(neu):
                raise SystemExit(f"Basis-Image nennt keinen Commit für {app['name']}")
            if neu != app["commit"]:
                aenderungen.append({"name": app["name"], "alt": app["commit"], "neu": neu})
                app["commit"] = neu
    return aenderungen


def zweige_anheben(apps: list) -> list[dict]:
    aenderungen = []
    for app in apps:
        if app.get("fest") and SHA.match(app.get("commit", "")):
            continue
        neu = head(app["url"], app["branch"])
        if neu != app.get("commit"):
            aenderungen.append({"name": app["name"], "alt": app.get("commit", ""), "neu": neu})
            app["commit"] = neu
    return aenderungen


def feste_pruefen(apps: list) -> list[dict]:
    """Feste Apps mit eigenem Zweig, deren Zweig weiter ist als der Commit in der Liste. Ändert nichts.

    frappe und erpnext folgen dem Basis-Image und fehlen hier; die übrigen festen Apps hebt niemand
    automatisch an, deshalb meldet der nächtliche Lauf einen neuen Stand, damit er nicht übersehen wird."""
    neu = []
    for app in apps:
        if not app.get("fest") or app["name"] in ("frappe", "erpnext"):
            continue
        kopf = head(app["url"], app["branch"])
        if kopf != app.get("commit"):
            neu.append({"name": app["name"], "alt": app.get("commit", ""), "neu": kopf})
    return neu


def _argument(name: str) -> str | None:
    if name not in sys.argv:
        return None
    i = sys.argv.index(name)
    wert = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
    return None if wert.startswith("--") else wert


def main() -> int:
    apps = json.loads(APPS.read_text(encoding="utf-8"))
    probleme = fehler(apps)
    if probleme:
        raise SystemExit("deploy/apps.json: " + "; ".join(probleme))
    if "--check" in sys.argv:
        basis_lesen(CONTAINERFILE.read_text(encoding="utf-8"))
        print(f"{len(apps)} Apps mit festem Commit")
        return 0
    if "--feste-melden" in sys.argv:
        for a in feste_pruefen(apps):
            print(f"{a['name']}: {a['alt'][:12]} -> {a['neu'][:12]} (von Hand prüfen und anheben)")
        return 0
    if "--basis" in sys.argv:
        aenderungen = basis_anheben(apps, _argument("--basis"))
    else:
        aenderungen = zweige_anheben(apps)
    for a in aenderungen:
        print(f"{a['name']}: {a['alt'][:12] or '-'} -> {a['neu'][:12]}")
    APPS.write_text(json.dumps(apps, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    bericht = _argument("--bericht")
    if bericht:
        pfad = pathlib.Path(bericht)
        bisher = json.loads(pfad.read_text(encoding="utf-8")) if pfad.exists() else []
        pfad.write_text(json.dumps(bisher + aenderungen, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
