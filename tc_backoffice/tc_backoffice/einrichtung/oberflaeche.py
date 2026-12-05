"""BO-04: Name und Logo oben im Desk, Browser-Symbol. Dateien unter public/images/marke/ (aus dem Produkt)."""

import frappe

NAME = "Träger Complete"
LOGO = "/assets/tc_backoffice/images/marke/logo-waagerecht-dunkel.svg"
SYMBOL = "/assets/tc_backoffice/images/marke/favicon.svg"


def einrichten():
	_setzen("Website Settings", {"app_name": NAME, "app_logo": LOGO, "favicon": SYMBOL})
	_setzen("Navbar Settings", {"app_logo": LOGO})
	_setzen("System Settings", {"app_name": NAME})


def _setzen(single: str, werte: dict):
	meta = frappe.get_meta(single)
	doc = frappe.get_single(single)
	geaendert = False
	for feld, wert in werte.items():
		if meta.has_field(feld) and doc.get(feld) != wert:
			doc.set(feld, wert)
			geaendert = True
	if geaendert:
		doc.flags.ignore_mandatory = True
		doc.save(ignore_permissions=True)
