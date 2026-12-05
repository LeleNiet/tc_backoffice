"""Pakete und Smart im Backoffice pflegen: Felder am Kunden und die drei Paket-Masken."""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from tc_backoffice.plattform import pakete_anlegen

KUNDE = [
	dict(fieldname="tc_ki_abschnitt", label="Smart (KI im Produkt)", fieldtype="Section Break", insert_after="tc_zahlungsweg", collapsible=1),
	dict(
		fieldname="tc_ki_aus",
		label="Smart für diesen Träger aus",
		fieldtype="Check",
		insert_after="tc_ki_abschnitt",
		description="Gilt im Produkt ab der nächsten Nachricht. Ob Smart im Paket ist, regelt das Paket.",
	),
	dict(fieldname="tc_ki_spalte", fieldtype="Column Break", insert_after="tc_ki_aus"),
	dict(
		fieldname="tc_ki_modell",
		label="Eigenes Modell",
		fieldtype="Data",
		insert_after="tc_ki_spalte",
		description="Leer: wie in den KI-Einstellungen für alle Träger.",
	),
]


def einrichten():
	create_custom_fields({"Customer": KUNDE}, update=True)
	pakete_anlegen()
