#!/usr/bin/env python3
"""Wächter für die Aktualisierbarkeit (BO-21): tc_backoffice darf fremde Apps nur erweitern, nie ersetzen.

Aufruf: python3 scripts/waechter.py [Wurzel des Repositorys]   (Ausgang 1 bei einem Verstoß)

Geprüft wird ohne Frappe, nur am Quelltext:
- hooks.py: keine Hooks, die fremde Klassen oder Funktionen ersetzen (VERBOTENE_HOOKS),
  in fixtures keine DocTypes und keine Standard-Dateien fremder Apps;
- Python: kein Überschreiben von Attributen fremder Module oder Klassen (Monkey-Patching),
  weder per Zuweisung noch per setattr;
- Paket: kein Unterpaket mit dem Namen einer fremden App (würde deren Import überdecken);
- Bau: kein Ändern fremder Quellen beim Bauen (patch, git apply, sed -i auf apps/).

Was nur mit installierten Apps prüfbar ist (gleichnamige DocTypes, Vorlagen und Seiten, die eine
fremde Datei überdecken), prüft der Test tc_backoffice/betrieb/test_aktualisierbarkeit.py in der Site.
"""

import ast
import json
import pathlib
import re
import sys

WURZEL = pathlib.Path(__file__).resolve().parent.parent

# Hooks, die fremden Code ersetzen statt ihn zu erweitern.
VERBOTENE_HOOKS = {
	"override_doctype_class": "ersetzt die Python-Klasse eines fremden DocTypes",
	"override_whitelisted_methods": "ersetzt eine freigegebene Funktion einer fremden App",
	"override_doctype_dashboards": "ersetzt das Dashboard eines fremden DocTypes",
}
# fixtures dürfen Anpassungen (Custom Field, Property Setter, Client Script …) liefern, aber keine DocTypes.
VERBOTENE_FIXTURES = {"DocType", "DocField", "DocPerm", "Module Def"}

# Attribute von frappe, die zur Laufzeit beschrieben werden dürfen (Anfragezustand, kein fremder Code).
ERLAUBTE_FRAPPE_ATTRIBUTE = {"flags", "local", "response", "form_dict", "message_log"}

BAU_EINGRIFFE = re.compile(r"(\bpatch\s+-p|\bgit\s+apply\b|\bsed\s+-i\b[^\n]*\bapps/)")


def fremde_apps(wurzel: pathlib.Path) -> set[str]:
	apps = json.loads((wurzel / "deploy" / "apps.json").read_text(encoding="utf-8"))
	# Python-Pakete heißen wie die App; einige Pakete weichen ab und werden zusätzlich geschützt.
	return {a["name"] for a in apps} | {"frappe", "erpnext", "hrms", "helpdesk", "crm", "lms", "raven", "insights"}


def _wurzelname(knoten: ast.AST) -> str | None:
	while isinstance(knoten, (ast.Attribute, ast.Subscript)):
		knoten = knoten.value
	return knoten.id if isinstance(knoten, ast.Name) else None


def _attributkette(knoten: ast.AST) -> list[str]:
	kette = []
	while isinstance(knoten, ast.Attribute):
		kette.append(knoten.attr)
		knoten = knoten.value
	if isinstance(knoten, ast.Name):
		kette.append(knoten.id)
	return list(reversed(kette))


def _fremde_namen(baum: ast.AST, fremd: set[str]) -> set[str]:
	"""Namen, unter denen in dieser Datei fremde Module, Klassen oder Funktionen erreichbar sind."""
	namen = set()
	for knoten in ast.walk(baum):
		if isinstance(knoten, ast.Import):
			for alias in knoten.names:
				if alias.name.split(".")[0] in fremd:
					namen.add((alias.asname or alias.name).split(".")[0])
		elif isinstance(knoten, ast.ImportFrom) and knoten.module and knoten.level == 0:
			if knoten.module.split(".")[0] in fremd:
				namen.update(alias.asname or alias.name for alias in knoten.names)
	return namen


def _ist_eingriff(ziel: ast.AST, fremde_namen: set[str]) -> bool:
	if not isinstance(ziel, ast.Attribute):
		return False
	if _wurzelname(ziel) not in fremde_namen:
		return False
	kette = _attributkette(ziel)
	# frappe.flags.x = …, frappe.local.x = … sind Laufzeitzustand.
	return not (len(kette) >= 2 and kette[0] == "frappe" and kette[1] in ERLAUBTE_FRAPPE_ATTRIBUTE)


def python_pruefen(datei: pathlib.Path, fremd: set[str], anzeige: str) -> list[str]:
	try:
		baum = ast.parse(datei.read_text(encoding="utf-8"), filename=str(datei))
	except SyntaxError as fehler:
		return [f"{anzeige}: nicht lesbar ({fehler.msg})"]
	namen = _fremde_namen(baum, fremd)
	out = []
	for knoten in ast.walk(baum):
		ziele = []
		if isinstance(knoten, ast.Assign):
			ziele = knoten.targets
		elif isinstance(knoten, (ast.AugAssign, ast.AnnAssign)):
			ziele = [knoten.target]
		elif isinstance(knoten, ast.Delete):
			ziele = knoten.targets
		for ziel in ziele:
			for teil in ziel.elts if isinstance(ziel, ast.Tuple) else [ziel]:
				if _ist_eingriff(teil, namen):
					out.append(f"{anzeige}:{knoten.lineno}: überschreibt {'.'.join(_attributkette(teil))}")
		if (
			isinstance(knoten, ast.Call)
			and isinstance(knoten.func, ast.Name)
			and knoten.func.id in {"setattr", "delattr"}
			and knoten.args
			and _wurzelname(knoten.args[0]) in namen
			and _attributkette(knoten.args[0])[:2] not in (["frappe", a] for a in ERLAUBTE_FRAPPE_ATTRIBUTE)
		):
			out.append(f"{anzeige}:{knoten.lineno}: {knoten.func.id} auf {'.'.join(_attributkette(knoten.args[0]))}")
	return out


def hooks_pruefen(datei: pathlib.Path, anzeige: str) -> list[str]:
	baum = ast.parse(datei.read_text(encoding="utf-8"), filename=str(datei))
	out = []
	for knoten in baum.body:
		if not isinstance(knoten, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
			continue
		ziele = knoten.targets if isinstance(knoten, ast.Assign) else [knoten.target]
		for ziel in ziele:
			if not isinstance(ziel, ast.Name):
				continue
			if ziel.id in VERBOTENE_HOOKS:
				out.append(f"{anzeige}:{knoten.lineno}: {ziel.id} {VERBOTENE_HOOKS[ziel.id]}")
			if ziel.id == "fixtures":
				for teil in ast.walk(knoten.value):
					name = None
					if isinstance(teil, ast.Constant) and isinstance(teil.value, str):
						name = teil.value
					if name in VERBOTENE_FIXTURES:
						out.append(f"{anzeige}:{knoten.lineno}: fixtures mit {name} überschreiben fremde Definitionen")
	return out


def fixtures_pruefen(ordner: pathlib.Path, wurzel: pathlib.Path) -> list[str]:
	out = []
	for datei in sorted(ordner.glob("*.json")) if ordner.is_dir() else []:
		try:
			eintraege = json.loads(datei.read_text(encoding="utf-8"))
		except ValueError:
			out.append(f"{datei.relative_to(wurzel)}: kein gültiges JSON")
			continue
		for e in eintraege if isinstance(eintraege, list) else []:
			if isinstance(e, dict) and e.get("doctype") in VERBOTENE_FIXTURES:
				out.append(f"{datei.relative_to(wurzel)}: enthält {e['doctype']} {e.get('name', '')}".rstrip())
	return out


def bau_pruefen(wurzel: pathlib.Path) -> list[str]:
	out = []
	for datei in sorted((wurzel / "deploy").rglob("*")):
		if not datei.is_file() or datei.suffix in {".json", ".md", ".yaml", ".yml"}:
			continue
		for nr, zeile in enumerate(datei.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
			if zeile.lstrip().startswith("#"):
				continue
			if BAU_EINGRIFFE.search(zeile):
				out.append(f"{datei.relative_to(wurzel)}:{nr}: ändert fremde Quellen beim Bau")
	return out


def pruefen(wurzel: pathlib.Path = WURZEL) -> list[str]:
	paket = wurzel / "tc_backoffice" / "tc_backoffice"
	fremd = fremde_apps(wurzel) - {"tc_backoffice"}
	out = hooks_pruefen(paket / "hooks.py", "tc_backoffice/hooks.py")
	out += fixtures_pruefen(paket / "fixtures", wurzel)
	for datei in sorted(paket.rglob("*.py")):
		out += python_pruefen(datei, fremd, str(datei.relative_to(wurzel)))
	for unter in sorted(p for p in paket.iterdir() if p.is_dir()):
		if unter.name in fremd:
			out.append(f"{unter.relative_to(wurzel)}: Unterpaket mit dem Namen der fremden App {unter.name}")
	out += bau_pruefen(wurzel)
	return out


def main() -> int:
	wurzel = pathlib.Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else WURZEL
	verstoesse = pruefen(wurzel)
	for v in verstoesse:
		print(f"Verstoß: {v}", file=sys.stderr)
	if verstoesse:
		print("tc_backoffice darf fremde Apps nur erweitern (AGENTS.md, Leitplanken).", file=sys.stderr)
		return 1
	print("Wächter: keine Eingriffe in fremde Apps")
	return 0


if __name__ == "__main__":
	sys.exit(main())
