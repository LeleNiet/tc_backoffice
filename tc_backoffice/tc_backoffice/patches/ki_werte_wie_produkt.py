"""Auswahlwerte der Seite KI wie in der Plattform (Claude-API, Sonnet 5.5, Opus 5.5)."""

import frappe

ALT = {"anbieter": {"Claude API": "Claude-API"}, "berater": {"Claude Opus 5.5": "Opus 5.5", "Claude Sonnet 5.5": "Sonnet 5.5"}}


def execute():
	for feld, werte in ALT.items():
		alt = frappe.db.get_single_value("TC KI Einstellungen", feld)
		if alt in werte:
			frappe.db.set_single_value("TC KI Einstellungen", feld, werte[alt])
