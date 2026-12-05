"""BO-08: Felder am Kunden für die Verbindung zum Produkt."""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

KUNDE = [
	dict(fieldname="tc_produkt_abschnitt", label="Träger Complete", fieldtype="Tab Break", insert_after="companies"),
	dict(fieldname="tc_kurzname", label="Kurzname im Produkt", fieldtype="Data", insert_after="tc_produkt_abschnitt"),
	dict(fieldname="tc_mandant_id", label="Mandanten-ID", fieldtype="Data", read_only=1, no_copy=1, insert_after="tc_kurzname"),
	dict(fieldname="tc_crm_deal", label="Deal", fieldtype="Link", options="CRM Deal", read_only=1, no_copy=1, insert_after="tc_mandant_id"),
	dict(fieldname="tc_spalte_1", fieldtype="Column Break", insert_after="tc_crm_deal"),
	dict(fieldname="tc_rechnungsempfaenger", label="Rechnungsempfänger", fieldtype="Select", options="\nZentral\nJe Standort", insert_after="tc_spalte_1"),
	dict(fieldname="tc_zahlungsweg", label="Zahlungsweg", fieldtype="Select", options="\nÜberweisung\nLastschrift", insert_after="tc_rechnungsempfaenger"),
]


def einrichten():
	create_custom_fields({"Customer": KUNDE}, update=True)
