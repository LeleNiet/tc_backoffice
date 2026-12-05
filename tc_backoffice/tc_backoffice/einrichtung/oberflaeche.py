"""BO-04: Name und Logo oben im Desk, Browser-Symbol. Dateien unter public/images/marke/ (aus dem Produkt).

BO-22: Auf test-office steht in der site_config.json „tc_umgebung": "test". Dann trägt der Desk ein
rotes Band „TEST“ und der Name den Zusatz, damit niemand Test und Produktion verwechselt.
"""

import frappe

NAME = "Träger Complete"
# Helle Variante (dunkler Schriftzug): Frappe zeigt dieses Logo nur auf weißem Grund, auf der
# Anmeldeseite und in E-Mails. Im Desk steht stattdessen das App-Symbol aus hooks.py.
LOGO = "/assets/tc_backoffice/images/marke/logo-waagerecht-hell.svg"
SYMBOL = "/assets/tc_backoffice/images/marke/favicon.svg"


TEST_BAND = "<b>TEST</b>: Testumgebung, nur mit Testdaten und der Testinstanz des Produkts verbunden."


def ist_test() -> bool:
	return frappe.conf.get("tc_umgebung") == "test"


def einrichten():
	name = f"TEST {NAME}" if ist_test() else NAME
	_setzen("Website Settings", {"app_name": name, "app_logo": LOGO, "favicon": SYMBOL})
	_setzen("Navbar Settings", {"app_logo": LOGO})
	_setzen("System Settings", {"app_name": name})
	if ist_test():
		_setzen(
			"Navbar Settings",
			{
				"announcement_widget": TEST_BAND,
				"announcement_widget_color": "#C62828",
				"dismissible_announcement_widget": 0,
			},
		)
	elif frappe.db.get_single_value("Navbar Settings", "announcement_widget") == TEST_BAND:
		_setzen("Navbar Settings", {"announcement_widget": ""})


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
