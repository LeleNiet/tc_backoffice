"""Bundesland aus der Postleitzahl (Vorgabe 6.12.2026: Niemand sucht das Bundesland heraus, es wird gesetzt).

Die Zuordnung liegt in `plz_bundesland.json` (GeoNames, CC BY 4.0, erzeugt mit `scripts/plz_bundesland.py`).
Wenige Postleitzahlen reichen über eine Landesgrenze: Dort entscheidet der Ort, sonst das Land mit den meisten Orten.
Ist auch das offen, bleibt das Feld leer und lässt sich an der Anschrift von Hand setzen.
"""

import functools
import json
import re
from pathlib import Path

import frappe

DATEI = Path(__file__).with_name("plz_bundesland.json")
PLZ = re.compile(r"^\d{5}$")
DEUTSCHLAND = ("Germany", "Deutschland")


@functools.cache
def _zuordnung() -> tuple[dict, dict, dict]:
	daten = json.loads(DATEI.read_text(encoding="utf-8"))
	eindeutig = {plz: kurz for kurz, liste in daten["plz"].items() for plz in liste.split()}
	return daten["laender"], eindeutig, daten["mehrdeutig"]


def laender() -> list[str]:
	return sorted(_zuordnung()[0].values())


def zur_plz(plz: str | None, ort: str | None = None, bisher: str | None = None) -> str:
	"""Name des Bundeslands oder „“, wenn die Postleitzahl unbekannt ist oder sich nicht entscheiden lässt.
	`bisher`: Bei einer Postleitzahl über die Landesgrenze bleibt eine passende Angabe von Hand stehen."""
	namen, eindeutig, mehrdeutig = _zuordnung()
	plz = (plz or "").strip()
	if plz in eindeutig:
		return namen[eindeutig[plz]]
	grenze = mehrdeutig.get(plz)
	if not grenze:
		return ""
	gesucht = " ".join((ort or "").split()).casefold()
	orte = {name.casefold(): kurz for name, kurz in grenze["orte"].items()}
	if gesucht in orte:
		return namen[orte[gesucht]]
	if bisher and bisher in {namen[k] for k in orte.values()}:
		return bisher
	return namen.get(grenze["meist"], "")


def anschrift_vor_pruefung(doc, method=None):
	"""Address.validate: setzt das Bundesland deutscher Anschriften aus PLZ und Ort."""
	if doc.get("country") and doc.country not in DEUTSCHLAND:
		return
	plz = (doc.get("pincode") or "").strip()
	if not PLZ.match(plz):
		return
	land = zur_plz(plz, doc.get("city"), doc.get("state"))
	if land:
		doc.state = land


def deal_setzen(doc):
	"""CRM Deal: Bundesland zur Auswertung im Vertrieb, nie von Hand."""
	if doc.meta.has_field("tc_bundesland"):
		doc.tc_bundesland = zur_plz(doc.get("tc_plz"), doc.get("tc_ort")) or None


def nachziehen():
	"""Einrichtung, wiederholbar: Bestand ohne Bundesland bekommt es aus der Postleitzahl."""
	if frappe.get_meta("CRM Deal").has_field("tc_bundesland"):
		for zeile in frappe.get_all("CRM Deal", filters={"tc_plz": ["is", "set"], "tc_bundesland": ["is", "not set"]}, fields=["name", "tc_plz", "tc_ort"]):
			land = zur_plz(zeile.tc_plz, zeile.tc_ort)
			if land:
				frappe.db.set_value("CRM Deal", zeile.name, "tc_bundesland", land, update_modified=False)
	for zeile in frappe.get_all(
		"Address",
		filters={"pincode": ["is", "set"], "state": ["is", "not set"], "country": ["in", [*DEUTSCHLAND, ""]]},
		fields=["name", "pincode", "city"],
	):
		land = zur_plz(zeile.pincode, zeile.city) if PLZ.match((zeile.pincode or "").strip()) else ""
		if land:
			frappe.db.set_value("Address", zeile.name, "state", land, update_modified=False)
