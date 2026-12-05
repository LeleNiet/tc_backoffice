"""Pakete: die drei Masken „TC Paket“ weichen der einen Maske „TC Pakete“ (Funktion je Paket wie in der Plattform).

Die Daten liegen im Produkt und werden beim nächsten Öffnen oder stündlich neu gelesen.
"""

import frappe


def execute():
	for doctype in ("TC Paket",):
		if frappe.db.exists("DocType", doctype):
			frappe.delete_doc("DocType", doctype, ignore_missing=True, force=True)
