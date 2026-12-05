"""Pakete und Smart im Backoffice pflegen: Felder am Kunden und die drei Paket-Masken.

Die Smart-Felder am Kunden liegen auf Rechtestufe 1: ändern nur Technik (und System Manager),
lesen Geschäftsführung sowie Onboarding und Support. Der Server prüft beim Speichern zusätzlich.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from tc_backoffice.einrichtung.rechte import recht
from tc_backoffice.plattform import KI_PFLEGE_ROLLEN, pakete_anlegen

KUNDE = [
	dict(fieldname="tc_ki_abschnitt", label="Smart (KI im Produkt)", fieldtype="Section Break", insert_after="tc_zahlungsweg", collapsible=1),
	dict(
		fieldname="tc_ki_aus",
		permlevel=1,
		label="Smart für diesen Träger aus",
		fieldtype="Check",
		insert_after="tc_ki_abschnitt",
		description="Gilt im Produkt ab der nächsten Nachricht. Ob Smart im Paket ist, regelt das Paket.",
	),
	dict(fieldname="tc_ki_spalte", fieldtype="Column Break", insert_after="tc_ki_aus"),
	dict(
		fieldname="tc_ki_modell",
		permlevel=1,
		label="Eigenes Modell",
		fieldtype="Data",
		insert_after="tc_ki_spalte",
		description="Leer: wie in den KI-Einstellungen für alle Träger.",
	),
]


# Titel der Masken im Desk (statt der technischen Namen), wie die Bereiche der Plattform heißen
TITEL = {
	"TC Pakete": "Pakete",
	"TC Plattform Einstellungen": "Plattform-Einstellungen",
	"TC KI Einstellungen": "KI",
	"TC KI Anweisung": "Fassung der Anweisungen",
	"TC Paket Funktion": "Funktion je Paket",
}


def titel_uebersetzen(titel: dict | None = None):
	sprache = frappe.db.get_single_value("System Settings", "language") or "de"
	for quelle, ziel in (titel or TITEL).items():
		name = frappe.db.get_value("Translation", {"language": sprache, "source_text": quelle})
		if name:
			frappe.db.set_value("Translation", name, "translated_text", ziel)
		else:
			frappe.get_doc({"doctype": "Translation", "language": sprache, "source_text": quelle, "translated_text": ziel}).insert(ignore_permissions=True)
	frappe.clear_cache()


def _fachquellen():
	"""Vorbelegung der freigegebenen Fachquellen wie im Produkt (STANDARD_FACHQUELLEN), solange die KI-Einstellungen
	weder gepflegt noch aus dem Produkt gelesen sind. Ohne Auftrag: Die Wahrheit bleibt im Produkt."""
	if frappe.db.get_single_value("TC KI Einstellungen", "uebergabe") or frappe.db.get_single_value("TC KI Einstellungen", "fachquellen"):
		return
	vorgabe = frappe.get_meta("TC KI Einstellungen").get_field("fachquellen").default
	frappe.db.set_single_value("TC KI Einstellungen", "fachquellen", vorgabe)


def einrichten():
	create_custom_fields({"Customer": KUNDE}, update=True)
	for rolle in KI_PFLEGE_ROLLEN:
		recht("Customer", rolle, 1, {"read": 1, "write": 1})
	for rolle in ("TC Geschäftsführung", "TC Onboarding Support"):
		recht("Customer", rolle, 1, {"read": 1})
	pakete_anlegen()
	frappe.get_attr("tc_backoffice.plattform_einstellungen.anlegen")()
	_fachquellen()
	titel_uebersetzen()
