"""BO-04: Name und Logo oben im Desk, Browser-Symbol, Namen und Symbole der App-Kacheln. Dateien unter public/images/marke/ (aus dem Produkt).

BO-22: Auf test-office steht in der site_config.json „tc_umgebung": "test". Dann trägt der Desk ein
rotes Band „TEST“ und der Name den Zusatz, damit niemand Test und Produktion verwechselt.
"""

import frappe

NAME = "Träger Complete"
# Quadratisches Symbol auf eigenem farbigem Grund: Frappe zeigt dieses Logo oben links in der
# Kopfzeile (hell und dunkel), auf der Anmeldeseite und in E-Mails. Ein breites Logo schiebt
# in der Kopfzeile die Suche aus der Mitte, ein Schriftzug wäre im Dunkelmodus unlesbar.
MARKE = "/assets/tc_backoffice/images/marke/"
LOGO = MARKE + "app-kachel.svg"

# Kacheln auf dem Schreibtisch: kurze deutsche Namen ohne Frappe/ERPNext (sipgate bleibt
# sipgate), eigenes Symbol, wo die App keines hat. Frappe baut die Liste beim Anmelden (bootinfo.app_data); geändert wird sie
# über den Hook extend_bootinfo, ohne fremden Code. Der Desk übersetzt die Namen noch einmal;
# deshalb nur Namen, die keine deutsche Übersetzung haben („Personal“ würde zu „Persönlich“).
KACHELN = {
	"frappe": {"app_title": "System"},
	"erpnext": {"app_title": "ERP"},
	"hrms": {"app_title": "Personalwesen"},
	"working_time": {"app_title": "Arbeitszeit", "app_logo_url": MARKE + "kachel-arbeitszeit.svg"},
	"sipgate": {"app_title": "sipgate", "app_logo_url": MARKE + "kachel-sipgate.svg"},
	"raven": {"app_title": "Nachrichten"},
	"insights": {"app_title": "Auswertungen"},
}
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


# Reihenfolge der Kacheln von links nach rechts (Wunsch Nutzer 5.12.2026); Arbeitszeit war nicht
# genannt und steht hinter Personalwesen. Nicht genannte Apps folgen danach, „System“ ganz am Ende.
REIHENFOLGE = [
	"erpnext", "crm", "helpdesk", "tc_backoffice", "hrms", "working_time", "lms", "raven", "sipgate",
]
ZULETZT = "frappe"

# Die eigene App heißt „App Control“; Marke und Firmenname bleiben „Träger Complete“.
# Kopf der Leiste links: Frappe zeigt dort den Namen des Moduls, solange es kein eigenes
# Sidebar-Dokument gibt; der Modulname „Traeger Complete“ bleibt als interner Schlüssel.
MODUL = "Traeger Complete"
APP_NAME = "App Control"


def kacheln(bootinfo):
	for app in bootinfo.get("app_data") or []:
		app.update(KACHELN.get(app.get("app_name"), {}))
		if app.get("app_name") in REIHENFOLGE:
			app["sequence_id"] = 10 * (REIHENFOLGE.index(app["app_name"]) + 1)
		elif app.get("app_name") == ZULETZT:
			app["sequence_id"] = 100000
	leiste = (bootinfo.get("module_sidebars") or {}).get(MODUL)
	if leiste is not None:
		leiste["label"] = APP_NAME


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
