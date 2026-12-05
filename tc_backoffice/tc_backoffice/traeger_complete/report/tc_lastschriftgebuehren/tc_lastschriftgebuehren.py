"""Lastschriftgebühren je Monat (Plan, „Wann sich der Wechsel zu GoCardless lohnt“).

Gezählt wird jeder ausgelöste Einzug im Monat seines Einzugstags. Die Gebühr je Einzug steht in
TC Lastschrift (Schätzung nach Tarif), Rückgaben kosten die Gebühr aus den TC Einstellungen.
Beträge Cent-genau mit Decimal.
"""

from collections import OrderedDict
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _

from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen

CENT = Decimal("0.01")
AUSGELOEST = ("Ausgelöst", "Eingegangen", "Fehlgeschlagen", "Zurückgegeben")


def _d(wert) -> Decimal:
	return Decimal(str(wert or 0)).quantize(CENT, ROUND_HALF_UP)


def columns():
	return [
		{"fieldname": "monat", "label": _("Monat"), "fieldtype": "Data", "width": 100},
		{"fieldname": "einzuege", "label": _("Einzüge"), "fieldtype": "Int", "width": 90},
		{"fieldname": "betrag", "label": _("Eingezogen"), "fieldtype": "Currency", "options": "EUR", "width": 130},
		{"fieldname": "gebuehr_einzug", "label": _("Gebühren Einzug"), "fieldtype": "Currency", "options": "EUR", "width": 140},
		{"fieldname": "rueckgaben", "label": _("Rückgaben"), "fieldtype": "Int", "width": 100},
		{"fieldname": "gebuehr_rueckgabe", "label": _("Gebühren Rückgabe"), "fieldtype": "Currency", "options": "EUR", "width": 150},
		{"fieldname": "gebuehr", "label": _("Gebühren gesamt"), "fieldtype": "Currency", "options": "EUR", "width": 140},
	]


def zeilen(von=None, bis=None) -> list[dict]:
	filters = {"status": ["in", AUSGELOEST], "einzugstag": ["is", "set"]}
	if von and bis:
		filters["einzugstag"] = ["between", [von, bis]]
	elif von:
		filters["einzugstag"] = [">=", von]
	elif bis:
		filters["einzugstag"] = ["<=", bis]
	rueckgabe = _d(einstellungen().get("lastschrift_gebuehr_rueckgabe"))
	monate: OrderedDict[str, dict] = OrderedDict()
	for e in frappe.get_all(
		"TC Lastschrift", filters=filters, fields=["einzugstag", "status", "betrag", "gebuehr"], order_by="einzugstag asc"
	):
		monat = str(e.einzugstag)[:7]
		z = monate.setdefault(
			monat,
			{"monat": monat, "einzuege": 0, "betrag": Decimal(0), "gebuehr_einzug": Decimal(0), "rueckgaben": 0, "gebuehr_rueckgabe": Decimal(0)},
		)
		z["einzuege"] += 1
		z["gebuehr_einzug"] += _d(e.gebuehr)
		if e.status == "Eingegangen":
			z["betrag"] += _d(e.betrag)
		if e.status == "Zurückgegeben":
			z["rueckgaben"] += 1
			z["gebuehr_rueckgabe"] += rueckgabe
	for z in monate.values():
		z["gebuehr"] = z["gebuehr_einzug"] + z["gebuehr_rueckgabe"]
	return list(monate.values())


def execute(filters=None):
	filters = filters or {}
	daten = [{k: (float(v) if isinstance(v, Decimal) else v) for k, v in z.items()} for z in zeilen(filters.get("von"), filters.get("bis"))]
	return columns(), daten
