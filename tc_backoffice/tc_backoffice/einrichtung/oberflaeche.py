"""BO-04: Name und Logo oben im Desk, Browser-Symbol, Namen und Symbole der App-Kacheln. Dateien unter public/images/marke/ (aus dem Produkt).

BO-22: Auf test-office steht in der site_config.json „tc_umgebung": "test". Dann trägt der Desk ein
rotes Band „TEST“ und der Name den Zusatz, damit niemand Test und Produktion verwechselt.
"""

import frappe

NAME = "Träger Complete"
# Träger-Complete-Logo mit dunklem Schriftzug: Frappe zeigt es oben links auf dem
# Startbildschirm, auf der Anmeldeseite und in E-Mails (Wunsch Nutzer 5.12.2026).
# public/css/kopfzeile.css hält die Suche mittig und tauscht im Dunkelmodus auf den hellen Schriftzug.
MARKE = "/assets/tc_backoffice/images/marke/"
LOGO = MARKE + "logo-waagerecht-hell.svg"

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
	# Insights meldet sich selbst nicht als Kachel an (kein add_to_apps_screen); siehe kacheln()
	"insights": {
		"app_title": "Insights",
		"app_route": "/insights",
		"app_logo_url": "/assets/insights/frontend/favicon.png",
	},
}
SYMBOL = "/assets/tc_backoffice/images/marke/favicon.svg"


TEST_BAND = "<b>TEST</b>: Testumgebung, nur mit Testdaten und der Testinstanz des Produkts verbunden."


def ist_test() -> bool:
	return frappe.conf.get("tc_umgebung") == "test"


# Sichtbare Namen der eigenen DocTypes und Berichte ohne „TC“ (Wunsch Nutzer 5.12.2026), wie in der Leiste
# links (`traeger_complete/sidebar/`). Einzelne Masken von Pakete und KI benennt plattform.TITEL danach genauer.
TITEL = {
	"TC Pakete": "Pakete",
	"TC KI Einstellungen": "KI",
	"TC Mandantenstatus": "Mandanten",
	"TC Neuigkeit": "Was ist neu?",
	"TC Aktualisierung": "Geplante Aktualisierungen",
	"TC Vertrag": "Verträge",
	"TC Vertragsvorlage": "Vertragsvorlagen",
	"TC Rechnungslauf": "Monatslauf",
	"TC Nutzungsmeldung": "Nutzungsmeldungen",
	"TC Preisaenderung": "Preisänderungen",
	"TC Einschraenkungsvorschlag": "Vorschläge „nur lesen“",
	"TC Einschraenkung": "Einschränkungen",
	"TC Beleg": "Belege",
	"TC Kontoauszug": "Kontoauszüge",
	"TC Lastschriftmandat": "Lastschriftmandate",
	"TC Lastschrift": "Lastschriften",
	"TC Lastschriftgebuehren": "Lastschriftgebühren",
	"TC Checklistenvorlage": "Checklisten-Vorlagen",
	"TC Zugangscheckliste": "Checklisten Ein- und Austritt",
	"TC Lohnbericht": "Lohnbericht",
	"TC Produktauftrag": "Aufträge ans Produkt",
	"TC Schnittstellenprotokoll": "Schnittstellenprotokoll",
	"TC Tagesstand": "Tagesstand",
	"TC KI Anweisung": "Fassungen der Anweisungen",
	"TC Revolut Meldung": "Bankmeldungen",
	"TC Startwert": "Startwerte der Nummern",
	"TC Einstellungen": "Einstellungen",
}


def einrichten():
	from tc_backoffice.einrichtung.plattform import titel_uebersetzen

	titel_uebersetzen(TITEL)
	startseite()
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


STARTSEITE = "App Control Übersicht"


def startseite():
	"""Übersicht der Startseite von App Control (Gruppen als Karten mit Symbol, je Eintrag eine Unterzeile) als Custom HTML
	Block aus den Dateien in `einrichtung/startseite/`. Der Workspace bindet ihn unter den Kennzahlen ein."""
	ordner = frappe.get_app_path("tc_backoffice", "einrichtung", "startseite")
	inhalt = {feld: open(f"{ordner}/uebersicht.{endung}", encoding="utf-8").read() for feld, endung in (("html", "html"), ("style", "css"), ("script", "js"))}
	if frappe.db.exists("Custom HTML Block", STARTSEITE):
		block = frappe.get_doc("Custom HTML Block", STARTSEITE)
		if all(block.get(k) == v for k, v in inhalt.items()) and not block.private:
			return
		block.update({**inhalt, "private": 0})
		block.save(ignore_permissions=True)
	else:
		frappe.get_doc({"doctype": "Custom HTML Block", "__newname": STARTSEITE, **inhalt, "private": 0}).insert(ignore_permissions=True, set_name=STARTSEITE)


# Reihenfolge der Kacheln von links nach rechts (Wunsch Nutzer 5.12.2026); Arbeitszeit war nicht
# genannt und steht hinter Personalwesen. Nicht genannte Apps folgen danach, „System“ ganz am Ende.
REIHENFOLGE = [
	"erpnext", "crm", "helpdesk", "tc_backoffice", "hrms", "working_time", "lms", "raven", "sipgate",
	"insights",
]
ZULETZT = "frappe"
INSIGHTS_ROLLEN = {"Insights User", "Insights Admin", "System Manager"}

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
		if app.get("app_name") == "insights":
			# nur für Nutzer, die Insights auch öffnen dürfen (Rollen wie in insights.api)
			app["on_apps_screen"] = bool(INSIGHTS_ROLLEN & set(frappe.get_roles()))
	leiste = (bootinfo.get("module_sidebars") or {}).get(MODUL)
	if leiste is not None:
		leiste["label"] = APP_NAME


@frappe.whitelist()
def apps_liste():
	"""App-Umschalter in CRM, Helpdesk und Lernen: dieselben Namen, Symbole und dieselbe
	Reihenfolge wie die Kacheln. Ersetzt frappe.apps.get_apps über den Hook
	override_whitelisted_methods und ruft das Original auf; „Desk“ fügen die Apps selbst hinzu."""
	from frappe.apps import get_apps

	apps = [dict(a) for a in get_apps()]
	if INSIGHTS_ROLLEN & set(frappe.get_roles()) and not any(a["name"] == "insights" for a in apps):
		apps.append({"name": "insights", "title": "", "logo": None, "route": None})
	for app in apps:
		kachel = KACHELN.get(app["name"], {})
		app["title"] = kachel.get("app_title") or app.get("title")
		app["logo"] = kachel.get("app_logo_url") or app.get("logo")
		app["route"] = kachel.get("app_route") or app.get("route")
	if any(a["name"] == "tc_backoffice" for a in apps):
		next(a for a in apps if a["name"] == "tc_backoffice")["title"] = APP_NAME
	rang = {name: i for i, name in enumerate(REIHENFOLGE)}
	return sorted(apps, key=lambda a: rang.get(a["name"], len(rang)))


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
