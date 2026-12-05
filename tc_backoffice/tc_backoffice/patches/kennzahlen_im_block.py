"""Die Startseite von App Control zeigt keine Kennzahlen mehr (Wunsch Nutzer 5.12.2026); die alten Number Cards
des eigenen Moduls werden entfernt."""

import frappe

ALT = ("Aktive Mandanten", "Offene Rechnungen", "Belege zur Freigabe", "Aufträge mit Fehler")


def execute():
	for name in ALT:
		if frappe.db.get_value("Number Card", name, "module") == "Traeger Complete":
			frappe.delete_doc("Number Card", name, ignore_permissions=True, force=True)
