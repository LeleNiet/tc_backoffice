"""Geplante Aktualisierung mit dem Wortlaut der Plattform: „Eingetragen“ heißt „Angekündigt“, „Abgesagt“ heißt
„Zurückgenommen“. Der Vorlauf der Ankündigung ist eine eigene Plattform-Einstellung (TC Plattform Einstellungen) und
übernimmt den Wert der zuletzt angekündigten Aktualisierung."""

import frappe

DT = "TC Aktualisierung"
UMBENANNT = {"Eingetragen": "Angekündigt", "Abgesagt": "Zurückgenommen"}


def execute():
	for alt, neu in UMBENANNT.items():
		for feld in ("zustand", "stand_im_produkt"):
			frappe.db.set_value(DT, {feld: alt}, feld, neu, update_modified=False)
	if frappe.db.get_single_value("TC Plattform Einstellungen", "vorlauf_stunden"):
		return
	zuletzt = None
	if frappe.db.has_column(DT, "vorlauf_stunden"):
		zuletzt = frappe.db.get_value(DT, {"zustand": "Angekündigt", "vorlauf_stunden": [">", 0]}, "vorlauf_stunden", order_by="modified desc")
	frappe.db.set_single_value("TC Plattform Einstellungen", "vorlauf_stunden", int(zuletzt or 24))
