"""BO-04: Name und Logo oben im Desk, Browser-Symbol, Namen und Symbole der App-Kacheln. Dateien unter public/images/marke/ (aus dem Produkt).

BO-22: Auf test-office steht in der site_config.json „tc_umgebung": "test". Dann trägt der Desk ein
rotes Band „TEST“ und der Name den Zusatz, damit niemand Test und Produktion verwechselt.
"""

import json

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
# Ladebild beim Öffnen des Desks (Feld splash_image der Website Settings, sonst Frappe-Logo)
LADEBILD = MARKE + "logo-gestapelt-hell.svg"


TEST_BAND = "<b>TEST</b>: Testumgebung, nur mit Testdaten und der Testinstanz des Produkts verbunden."


def ist_test() -> bool:
	return frappe.conf.get("tc_umgebung") == "test"


# Sichtbare Namen der eigenen DocTypes und Berichte ohne „TC“ (Wunsch Nutzer 5.12.2026), wie in der Leiste
# links (`traeger_complete/sidebar/`). Einzelne Masken von Pakete und KI benennt plattform.TITEL danach genauer.
TITEL = {
	"TC Pakete": "Pakete",
	"TC Plattform Einstellungen": "Plattform-Einstellungen",
	"TC KI Einstellungen": "KI",
	"TC Mandantenstatus": "Träger (Stand)",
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


# App-Umschalter in CRM, Helpdesk und Lernen (frappe.apps.get_apps übersetzt die Titel aus
# add_to_apps_screen): dieselben Namen wie die Kacheln, ohne fremde Funktionen zu ersetzen.
UMSCHALTER = {"ERPNext": "ERP", "Frappe HR": "Personalwesen", "Working Time": "Arbeitszeit", "Sipgate": "sipgate"}
UMSCHALTER_PFADE = {"/api/method/frappe.apps.get_apps", "/api/v2/method/frappe.apps.get_apps"}


def umschalter_symbole(response=None, request=None):
	"""Hook after_request: Symbole im App-Umschalter von CRM, Helpdesk und Lernen wie auf den Kacheln.

	frappe.apps.get_apps nimmt das Symbol aus add_to_apps_screen der jeweiligen App; Arbeitszeit und
	sipgate bringen dort das Herstellerlogo mit. Das Original läuft unverändert, danach wird in seiner
	Antwort nur das Feld „logo“ der Apps aus KACHELN ersetzt. Übersteht Aktualisierungen, weil kein
	fremder Code und keine fremde Datei geändert wird."""
	if response is None or request is None or request.path not in UMSCHALTER_PFADE or response.status_code != 200:
		return
	if response.mimetype != "application/json":
		return
	try:
		daten = json.loads(response.get_data())
	except ValueError:
		return
	apps = daten.get("message") if "message" in daten else daten.get("data")
	if not isinstance(apps, list):
		return
	geaendert = False
	for app in apps:
		logo = isinstance(app, dict) and KACHELN.get(app.get("name"), {}).get("app_logo_url")
		if logo and app.get("logo") != logo:
			app["logo"] = logo
			geaendert = True
	if geaendert:
		response.set_data(json.dumps(daten, separators=(",", ":"), ensure_ascii=False))


def einrichten():
	from tc_backoffice.einrichtung.plattform import titel_uebersetzen

	titel_uebersetzen(TITEL | UMSCHALTER)
	startseite()
	name = f"TEST {NAME}" if ist_test() else NAME
	_setzen("Website Settings", {"app_name": name, "app_logo": LOGO, "favicon": SYMBOL, "splash_image": LADEBILD})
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
	leisten = bootinfo.get("module_sidebars") or {}
	leiste = leisten.get(MODUL)
	if leiste is not None:
		leiste["label"] = APP_NAME
	# Eigene Leisten, die in ERP oder Personalwesen eingehängt sind, gehören dorthin: sonst
	# zählt der Desk sie unter „Module“ von App Control (Wunsch Nutzer 5.12.2026).
	for name, app in eingehaengte_leisten().items():
		if name in leisten and app in frappe.get_installed_apps():
			leisten[name]["app"] = app


def eingehaengte_leisten() -> dict[str, str]:
	"""Leiste → App, in deren Leiste sie hängt."""
	from tc_backoffice.einrichtung import navigation, team

	zuordnung = {leiste: app for app, liste in navigation.EINGEHAENGT.items() for leiste, _symbol in liste}
	zuordnung[team.SEITENLEISTE] = "hrms"
	return zuordnung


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
