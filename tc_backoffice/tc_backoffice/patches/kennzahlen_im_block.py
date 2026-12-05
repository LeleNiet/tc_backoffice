"""Die Kennzahlen der Startseite kommen jetzt aus kennzahlen.werte im Übersichtsblock; die alten Number Cards
von App Control (eigenes Modul) werden entfernt."""

import frappe

ALT = ("Aktive Mandanten", "Offene Rechnungen", "Belege zur Freigabe", "Aufträge mit Fehler")


def execute():
	for name in ALT:
		if frappe.db.get_value("Number Card", name, "module") == "Traeger Complete":
			frappe.delete_doc("Number Card", name, ignore_permissions=True, force=True)
