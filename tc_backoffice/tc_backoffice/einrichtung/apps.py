"""Grundeinrichtung der Apps nach dem Plan (Apps und Module: „Zum Start fertig eingerichtet“).

Abgleich vom 5.12.2026 gegen eine frisch angelegte Site: Diese Punkte des Plans richtete bisher kein
Paket ein. Jeder Schritt ist wiederholbar und legt nur Fehlendes an; was Menschen im Desk pflegen
(Feiertage von Hand, eigene Kurse, Dashboards), bleibt unberührt.

„PDF on Submit“ bleibt bewusst ohne Dokumentart: Das Rechnungs-PDF archiviert die eigene App beim Versand
(rechnungslauf.dateien, rechnungsablage.pdf), bei ZUGFeRD mit eingebetteter E-Rechnung. Ein zweites PDF der App
würde dort als Original gefunden und die ZUGFeRD-Fassung verdrängen.

Vorschläge, die der Steuerberater oder die Gründer bestätigen: Anlagenkategorien und ihre Konten,
Auslagenarten und ihre Konten, Urlaubsarten. Arbeitszeitregeln folgen dem Arbeitszeitgesetz.
"""

from datetime import date

import frappe

from tc_backoffice.einrichtung.grunddaten import firma

# --- Anmeldung (Plan: Absicherung „Passkeys oder Zwei-Faktor für alle“; APPS_PRUEFUNG.md Auflagen 1, 5) ---
PASSKEY_EINSTELLUNGEN = {
	"login_with_passkey": 0,  # Anmeldung ohne Passwort aus
	"passkey_as_second_factor": 1,
	"passkey_2fa_allow_otp_fallback": 0,
	"passkey_sign_count_hard_fail": 1,
	"passkey_allow_first_enrollment_on_external_login": 0,
	"passkey_notify_on_change": 1,
}

# --- Feiertage am Sitz (HR: Urlaub; Helpdesk: SLA) ---
FEIERTAGE = "Feiertage am Sitz"
FEIERTAGE_JAHRE_VORAUS = 3

# --- HR: Urlaub und Auslagen ---
URLAUBSARTEN = [
	# Name, Werte
	("Urlaub", {"is_carry_forward": 1, "max_continuous_days_allowed": 0}),
	("Krankheit", {"allow_negative": 1}),
	("Unbezahlter Urlaub", {"is_lwp": 1, "allow_negative": 1}),
]
# Englische Vorgaben von Frappe HR, die durch die deutschen ersetzt sind (nur gelöscht, solange unbenutzt)
URLAUBSARTEN_ERSETZT = ("Privilege Leave", "Casual Leave", "Sick Leave", "Leave Without Pay", "Compensatory Off")
AUSLAGENARTEN_ERSETZT = ("Calls", "Food", "Medical", "Others", "Travel")
# Auslagenart, SKR04-Konto (Vorschlag, mit dem Steuerberater abstimmen)
AUSLAGENARTEN = [
	("Reisekosten", "6650"),
	("Übernachtung", "6660"),
	("Bewirtung", "6640"),
	("Bürobedarf", "6815"),
	("Telefon und Internet", "6810"),
	("Software und Lizenzen", "6837"),
	("Sonstige Auslagen", "6300"),
]

# --- Anlagen: Kategorie, SKR04-Konto, Nutzungsdauer in Monaten (Vorschlag, Steuerberater) ---
ANLAGEN = [
	("Computer und Laptops", "0650", 36),
	("Server und Netzwerk", "0650", 36),
	("Büromöbel", "0650", 156),
	("Geringwertige Wirtschaftsgüter", "0670", 12),
]

# --- Arbeitszeit (Arbeitszeitgesetz: höchstens 10 Stunden, 11 Stunden Ruhe, Pausen nach 6 und 9 Stunden) ---
ARBEITSZEITREGEL = "Arbeitszeitgesetz"
STUNDE = 3600

# --- Raven ---
RAVEN_ARBEITSBEREICH = "Träger Complete"
RAVEN_KANAL = "backoffice-alarme"

# --- Helpdesk ---
HD_STANDARD_TICKETART = "Frage"
HD_DEMO_TEAMS = ("Billing", "Product Experts")
HD_DEMO_ARTIKEL = "Introduction"

# --- Learning ---
LMS_KATEGORIE = "Träger Complete"
LMS_BEISPIELKONTEN = ("ash@ipp.com", "john.doe@example.com", "jane.smith@example.com", "jannat@example.com")

# --- Insights: Datenquelle, erste Kennzahlen, Dashboard „Nutzung“ ---
INSIGHTS_QUELLE = "Backoffice"
# Nur diese Tabellen darf das Konto der Auswertungen lesen (nie __Auth, tabUser o. Ä.). Eine neue Kennzahl
# auf einer weiteren Tabelle braucht hier einen Eintrag und einen Lauf von insights_konto.
INSIGHTS_TABELLEN = ("tabCustomer", "tabSales Invoice", "tabTC Tagesstand")
ABFRAGEN = {
	"TC Kunden": "SELECT COUNT(*) AS `Kunden` FROM `tabCustomer` WHERE disabled = 0",
	"TC Offene Posten": (
		"SELECT COALESCE(ROUND(SUM(outstanding_amount), 2), 0) AS `Offene Posten` "
		"FROM `tabSales Invoice` WHERE docstatus = 1 AND outstanding_amount > 0"
	),
	"TC Nutzung Verlauf": (
		"SELECT datum AS `Datum`, SUM(teilnehmende) AS `Teilnehmende`, SUM(mitarbeitende) AS `Mitarbeitende`, "
		"SUM(standorte_anzahl) AS `Standorte` FROM `tabTC Tagesstand` GROUP BY datum ORDER BY datum"
	),
	"TC Nutzung je Kunde": (
		"SELECT t.kunde AS `Kunde`, t.kundennummer AS `Kundennummer`, t.paket AS `Paket`, t.zustand AS `Zustand`, "
		"t.mitarbeitende AS `Mitarbeitende`, t.teilnehmende AS `Teilnehmende`, t.standorte_anzahl AS `Standorte`, "
		"t.datum AS `Stand` FROM `tabTC Tagesstand` t JOIN (SELECT kunde, MAX(datum) AS datum "
		"FROM `tabTC Tagesstand` GROUP BY kunde) l ON l.kunde = t.kunde AND l.datum = t.datum ORDER BY t.kunde"
	),
}
DASHBOARDS = {
	"Kennzahlen": [
		("Number", "TC Kunden", {"column": "Kunden", "title": "Kunden"}, {"x": 0, "y": 0, "w": 4, "h": 4}),
		("Number", "TC Offene Posten", {"column": "Offene Posten", "title": "Offene Posten (€)"}, {"x": 4, "y": 0, "w": 4, "h": 4}),
	],
	"Nutzung": [
		(
			"Line",
			"TC Nutzung Verlauf",
			{"title": "Verlauf", "xAxis": "Datum", "yAxis": ["Teilnehmende", "Mitarbeitende"]},
			{"x": 0, "y": 0, "w": 20, "h": 8},
		),
		("Table", "TC Nutzung je Kunde", {"title": "Stand je Kunde"}, {"x": 0, "y": 8, "w": 20, "h": 10}),
	],
}


HD_PORTALROLLEN = ("HD Customer", "HD Customer Manager")
# Englische Einführung „Getting started“ von Helpdesk (frappe-ui, je Person in User.onboarding_status).
# Schritte wie in helpdesk/desk/src/components/layouts/Sidebar.vue; fehlt ein Name, zeigt Helpdesk ihn offen.
HD_EINFUEHRUNG = "helpdesk_onboarding_status"
HD_EINFUEHRUNG_SCHRITTE = (
	"setup_email_account",
	"invite_agents",
	"setup_sla",
	"create_first_ticket",
	"assign_to_agent",
	"reply_on_ticket",
	"comment_on_ticket",
	"first_article",
	"add_invite_contact",
	"explore_customer_portal",
)


def einrichten():
	_anmeldung()
	_feiertage()
	_urlaub()
	_auslagen()
	_anlagen()
	_arbeitszeit()
	_raven()
	_helpdesk()
	_learning()
	_insights()


def _da(doctype: str) -> bool:
	return bool(frappe.db.exists("DocType", doctype))


def _setzen(single: str, werte: dict):
	if not _da(single):
		return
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


def _konto(nummer: str) -> str | None:
	return frappe.db.get_value("Account", {"company": firma(), "account_number": nummer, "is_group": 0}, "name")


def zwei_faktor_erzwingen() -> bool:
	"""Zwei-Faktor für alle, außer in der Wegwerf-Umgebung mit Entwicklermodus (dort fragte jede
	Anmeldung als Administrator nach einem Code). Test- und Produktionsserver haben nie den Entwicklermodus."""
	return not frappe.conf.get("developer_mode")


def _anmeldung():
	"""Passkeys als zweiter Faktor. Die App verlangt dafür eine Domain (host_name der Site); ohne sie, etwa
	lokal unter localhost, bleiben die Sicherheitseinstellungen gesetzt und Passkeys aus, bis die Domain steht."""
	sicher = {k: v for k, v in PASSKEY_EINSTELLUNGEN.items() if k != "passkey_as_second_factor"}
	_setzen("Passkey Settings", sicher)
	if _da("Passkey Settings") and not frappe.db.get_single_value("Passkey Settings", "passkey_as_second_factor"):
		frappe.db.savepoint("tc_passkey")
		try:
			_setzen("Passkey Settings", {"passkey_as_second_factor": 1})
		except frappe.ValidationError:
			frappe.db.rollback(save_point="tc_passkey")
			frappe.clear_messages()
	if zwei_faktor_erzwingen():
		_setzen("System Settings", {"enable_two_factor_auth": 1, "two_factor_method": "OTP App"})


def _feiertage():
	"""Eine Feiertagsliste für den Sitz (Wochenenden und gesetzliche Feiertage im Bundesland der Einstellungen),
	vom 1.1.2026 bis drei Jahre voraus; Standard der Firma (Urlaub) und der SLA im Helpdesk."""
	import holidays

	from tc_backoffice.abrechnung import BUNDESLAENDER
	from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen

	bis = date(date.today().year + FEIERTAGE_JAHRE_VORAUS, 12, 31)
	land = einstellungen().get("bundesland_sitz")
	tage = holidays.country_holidays("DE", subdiv=BUNDESLAENDER.get(land), years=range(2026, bis.year + 1), language="de")
	soll = {}
	for jahr in range(2026, bis.year + 1):
		d = date(jahr, 1, 1)
		while d.year == jahr:
			if d.weekday() >= 5:
				soll[d] = ("Samstag", "Sonntag")[d.weekday() - 5]
			d = date.fromordinal(d.toordinal() + 1)
	for tag, name in tage.items():
		soll[tag] = name

	doc = frappe.get_doc("Holiday List", FEIERTAGE) if frappe.db.exists("Holiday List", FEIERTAGE) else frappe.new_doc("Holiday List")
	ist = {(frappe.utils.getdate(h.holiday_date), h.description) for h in doc.get("holidays", [])}
	if doc.is_new() or frappe.utils.getdate(doc.to_date) < bis or ist != set(soll.items()):
		doc.update({"holiday_list_name": FEIERTAGE, "from_date": "2026-01-01", "to_date": bis, "country": "DE"})
		doc.set(
			"holidays",
			[
				{"holiday_date": tag, "description": name, "weekly_off": int(tag.weekday() >= 5 and tag not in tage)}
				for tag, name in sorted(soll.items())
			],
		)
		doc.save(ignore_permissions=True)
	if frappe.db.get_value("Company", firma(), "default_holiday_list") != FEIERTAGE:
		frappe.db.set_value("Company", firma(), "default_holiday_list", FEIERTAGE)


def _urlaub():
	if not _da("Leave Type"):
		return
	for name, werte in URLAUBSARTEN:
		if not frappe.db.exists("Leave Type", name):
			frappe.get_doc({"doctype": "Leave Type", "leave_type_name": name, **werte}).insert(ignore_permissions=True)
	_unbenutzte_loeschen("Leave Type", URLAUBSARTEN_ERSETZT)


def _auslagen():
	if not _da("Expense Claim Type"):
		return
	for name, nummer in AUSLAGENARTEN:
		if frappe.db.exists("Expense Claim Type", name):
			continue
		konto = _konto(nummer)
		frappe.get_doc(
			{
				"doctype": "Expense Claim Type",
				"expense_type": name,
				"accounts": [{"company": firma(), "default_account": konto}] if konto else [],
			}
		).insert(ignore_permissions=True)
	_unbenutzte_loeschen("Expense Claim Type", AUSLAGENARTEN_ERSETZT)


def _unbenutzte_loeschen(doctype: str, namen):
	for name in namen:
		if not frappe.db.exists(doctype, name):
			continue
		frappe.db.savepoint("tc_loeschen")
		try:
			frappe.delete_doc(doctype, name, ignore_permissions=True)
		except frappe.LinkExistsError:
			frappe.db.rollback(save_point="tc_loeschen")
			frappe.clear_messages()


def _anlagen():
	if not _da("Asset Category"):
		return
	for name, nummer, monate in ANLAGEN:
		if frappe.db.exists("Asset Category", name):
			continue
		konto = _konto(nummer)
		if not konto:
			continue
		# Anlagekonten des SKR04 tragen in ERPNext keinen Kontotyp; die Kategorie verlangt „Fixed Asset“.
		if frappe.db.get_value("Account", konto, "account_type") != "Fixed Asset":
			frappe.db.set_value("Account", konto, "account_type", "Fixed Asset")
		frappe.get_doc(
			{
				"doctype": "Asset Category",
				"asset_category_name": name,
				"accounts": [{"company_name": firma(), "fixed_asset_account": konto, "depreciation_expense_account": _konto("6220")}],
				"finance_books": [
					{"depreciation_method": "Straight Line", "frequency_of_depreciation": 1, "total_number_of_depreciations": monate}
				],
			}
		).insert(ignore_permissions=True)


def _arbeitszeit():
	if not _da("Working Time Policy") or frappe.db.exists("Working Time Policy", ARBEITSZEITREGEL):
		return
	frappe.get_doc(
		{
			"doctype": "Working Time Policy",
			"__newname": ARBEITSZEITREGEL,
			"max_productive_time_per_day": 10 * STUNDE,
			"min_rest_between_days": 11 * STUNDE,
			"mandatory_breaks": [
				{"work_threshold": 6 * STUNDE, "required_break_minutes": 30 * 60},
				{"work_threshold": 9 * STUNDE, "required_break_minutes": 45 * 60},
			],
			"consider_holiday_list": 1,
		}
	).insert(ignore_permissions=True, set_name=ARBEITSZEITREGEL)


def _raven():
	"""Arbeitsbereich und Kanal für Alarme der eigenen App; der Kanal steht in den Einstellungen."""
	if not _da("Raven Channel"):
		return
	werte = {"channel_name": RAVEN_KANAL, "is_direct_message": 0, "is_thread": 0}
	if _da("Raven Workspace"):
		ws = frappe.db.get_value("Raven Workspace", {"workspace_name": RAVEN_ARBEITSBEREICH})
		if not ws:
			ws = frappe.get_doc(
				{"doctype": "Raven Workspace", "workspace_name": RAVEN_ARBEITSBEREICH, "type": "Private", "can_only_join_via_invite": 1}
			).insert(ignore_permissions=True).name
		werte["workspace"] = ws
	if not frappe.db.exists("Raven Channel", werte):
		frappe.get_doc(
			{
				"doctype": "Raven Channel",
				**werte,
				"type": "Private",
				"channel_description": "Alarme der eigenen App: Schnittstelle, Monatslauf, Zahlungen",
			}
		).insert(ignore_permissions=True)
	if not frappe.db.get_single_value("TC Einstellungen", "raven_kanal"):
		frappe.db.set_single_value("TC Einstellungen", "raven_kanal", RAVEN_KANAL)


def _helpdesk():
	"""Interne Wissensdatenbank, kein Kundenportal, Standardart „Frage“, Feiertage am Sitz; Beispieldaten weg."""
	if not _da("HD Settings"):
		return
	werte = {
		"public_knowledge_base": 0,
		"allow_anyone_to_create_tickets": 0,
		"hide_raise_ticket_button": 1,
		# ohne den englischen Einrichtungsassistenten von Helpdesk
		"setup_complete": 1,
		"initial_helpdesk_name_setup_skipped": 1,
	}
	if frappe.db.exists("HD Ticket Type", HD_STANDARD_TICKETART):
		werte["default_ticket_type"] = HD_STANDARD_TICKETART
	_setzen("HD Settings", werte)
	# Helpdesk trägt sich als Startseite nach der Anmeldung ein (für sein Kundenportal, auch an den Rollen der
	# Portalkunden, die der Administrator mit allen Rollen trägt). Ohne Portal beginnt jeder auf dem Schreibtisch.
	if frappe.db.get_single_value("Portal Settings", "default_portal_home") == "/helpdesk":
		frappe.db.set_single_value("Portal Settings", "default_portal_home", "")
	for rolle in frappe.get_all("Role", filters={"name": ["in", HD_PORTALROLLEN], "home_page": "/helpdesk"}, pluck="name"):
		frappe.db.set_value("Role", rolle, "home_page", None)
	frappe.cache.delete_key("home_page")
	for team in HD_DEMO_TEAMS:
		if frappe.db.exists("HD Team", team) and frappe.db.get_value("HD Team", team, "owner") == "Administrator":
			frappe.delete_doc("HD Team", team, ignore_permissions=True, force=True)
	# Den Beispielartikel löscht Helpdesk nicht, solange er der einzige seiner Kategorie ist: archivieren.
	for artikel in frappe.get_all(
		"HD Article", filters={"title": HD_DEMO_ARTIKEL, "owner": "Administrator", "status": ["!=", "Archived"]}, pluck="name"
	):
		frappe.db.set_value("HD Article", artikel, "status", "Archived")
	hd_einfuehrung_alle()
	_hd_feiertage()


def hd_einfuehrung_alle():
	"""Einführung von Helpdesk für alle Systemkonten als erledigt (after_migrate und Einrichtung)."""
	if not _da("HD Settings"):
		return
	for nutzer in frappe.get_all("User", filters={"user_type": "System User"}, pluck="name"):
		_hd_einfuehrung_erledigt(nutzer)


def hd_einfuehrung_aus(doc, method=None):
	"""Neue Konten (User.before_insert) beginnen ohne die englische Einführung von Helpdesk."""
	doc.onboarding_status = frappe.as_json(_hd_einfuehrung_status(doc.get("onboarding_status")), indent=None)


def _hd_einfuehrung_erledigt(nutzer: str):
	alt = frappe.db.get_value("User", nutzer, "onboarding_status")
	neu = frappe.as_json(_hd_einfuehrung_status(alt), indent=None)
	if neu != alt:
		frappe.db.set_value("User", nutzer, "onboarding_status", neu, update_modified=False)


def _hd_einfuehrung_status(wert) -> dict:
	"""Alle Schritte der Einführung als erledigt; andere Apps im selben Feld bleiben unberührt."""
	status = frappe.parse_json(wert) if wert else {}
	status = status if isinstance(status, dict) else {}
	namen = list(HD_EINFUEHRUNG_SCHRITTE)
	namen += [s.get("name") for s in status.get(HD_EINFUEHRUNG) or [] if isinstance(s, dict) and s.get("name") not in namen]
	status[HD_EINFUEHRUNG] = [{"name": n, "completed": True} for n in namen if n]
	return status


def _hd_feiertage():
	"""Die SLA rechnet Antwortzeiten ohne Wochenenden und Feiertage am Sitz."""
	if not _da("HD Service Holiday List") or not frappe.db.exists("Holiday List", FEIERTAGE):
		return
	quelle = frappe.get_doc("Holiday List", FEIERTAGE)
	doc = (
		frappe.get_doc("HD Service Holiday List", FEIERTAGE)
		if frappe.db.exists("HD Service Holiday List", FEIERTAGE)
		else frappe.new_doc("HD Service Holiday List")
	)
	soll = sorted((str(h.holiday_date), h.description) for h in quelle.holidays)
	ist = sorted((str(h.holiday_date), h.description) for h in doc.get("holidays", []))
	if doc.is_new() or ist != soll:
		doc.update({"holiday_list_name": FEIERTAGE, "from_date": quelle.from_date, "to_date": quelle.to_date})
		doc.set("holidays", [{"holiday_date": d, "description": b} for d, b in soll])
		doc.save(ignore_permissions=True)
	for sla in frappe.get_all("HD Service Level Agreement", filters={"default_sla": 1}, pluck="name"):
		if frappe.db.get_value("HD Service Level Agreement", sla, "holiday_list") != FEIERTAGE:
			frappe.db.set_value("HD Service Level Agreement", sla, "holiday_list", FEIERTAGE)


def _learning():
	"""Lernbereich ohne Gastzugang und Selbstregistrierung, ohne Stellenbörse; Beispielkurs und Beispielkonten weg."""
	if not _da("LMS Settings"):
		return
	if frappe.db.get_single_value("LMS Settings", "demo_data_present"):
		_lms_beispiele_entfernen()
	_setzen("LMS Settings", {"allow_guest_access": 0, "disable_signup": 1, "jobs": 0, "allow_job_posting": 0})
	if _da("LMS Category") and not frappe.db.exists("LMS Category", LMS_KATEGORIE):
		frappe.get_doc({"doctype": "LMS Category", "category": LMS_KATEGORIE}).insert(ignore_permissions=True)


def _lms_beispiele_entfernen():
	"""Beispielkurs, -gruppe und -konten von Learning entfernen. Die öffentliche Aufräumfunktion der App scheitert,
	solange die Beispielkonten in der Beispielgruppe eingeschrieben sind; deshalb vorher die Einschreibungen lösen.
	Gelingt es trotzdem nicht, werden die Beispielkonten wenigstens gesperrt (sie sind anmeldbare Website-Konten)."""
	from lms.lms.api import clear_demo_data

	frappe.db.savepoint("tc_lms_demo")
	try:
		for dt in ("LMS Batch Enrollment", "LMS Enrollment"):
			if _da(dt):
				frappe.db.delete(dt, {"member": ["in", LMS_BEISPIELKONTEN]})
		clear_demo_data()
	except Exception:
		frappe.db.rollback(save_point="tc_lms_demo")
		frappe.clear_messages()
		frappe.log_error(title="TC Einrichtung: Beispieldaten von Learning nicht entfernt, nächster Lauf versucht es erneut")
		for konto in LMS_BEISPIELKONTEN:
			if frappe.db.exists("User", konto):
				frappe.db.set_value("User", konto, "enabled", 0)
		for kurs in frappe.get_all("LMS Course", filters={"title": "A guide to Frappe Learning"}, pluck="name"):
			frappe.db.set_value("LMS Course", kurs, "published", 0)


def _insights():
	"""Erste Kennzahlen (Kunden, offene Posten) und Dashboard „Nutzung“ auf der Datenquelle „Backoffice“.

	Die Quelle liest über ein eigenes Datenbankkonto nur die Tabellen aus INSIGHTS_TABELLEN; anlegen kann es
	nur, wer das Root-Passwort von MariaDB hat (insights_konto, aus make site bzw. BETRIEB.md). Fehlt die
	Quelle, bleibt Insights ohne Kennzahlen; das Hauptkonto der Site wird nie verwendet."""
	if not _da("Insights Query") or not _da("Insights Data Source"):
		return
	if not frappe.db.get_single_value("Insights Settings", "setup_complete"):
		frappe.db.set_single_value("Insights Settings", "setup_complete", 1)
	quelle = frappe.db.get_value("Insights Data Source", {"title": INSIGHTS_QUELLE})
	if not quelle:
		return
	if frappe.db.get_value("Insights Data Source", quelle, "use_ssl") != insights_tls():
		frappe.db.set_value("Insights Data Source", quelle, "use_ssl", insights_tls())
	abfragen = {}
	for titel, sql in ABFRAGEN.items():
		name = frappe.db.get_value("Insights Query", {"title": titel})
		if not name:
			name = frappe.get_doc(
				{"doctype": "Insights Query", "title": titel, "data_source": quelle, "is_native_query": 1, "sql": sql}
			).insert(ignore_permissions=True).name
		abfragen[titel] = name
	for titel, kacheln in DASHBOARDS.items():
		if frappe.db.exists("Insights Dashboard", {"title": titel}):
			continue
		items = []
		for i, (art, abfrage, optionen, lage) in enumerate(kacheln, start=1):
			kennung = str(100000 + i)
			items.append(
				{
					"item_id": kennung,
					"item_type": art,
					"options": frappe.as_json({**optionen, "query": abfragen[abfrage]}),
					"layout": frappe.as_json({**lage, "i": kennung, "moved": False}),
				}
			)
		frappe.get_doc({"doctype": "Insights Dashboard", "title": titel, "items": items}).insert(ignore_permissions=True)


def insights_tls() -> int:
	"""TLS zur Datenbank für die Auswertungen: an, wenn die Site-Konfiguration es verlangt (Server mit getrennter
	Datenbank und vertrauenswürdigem Zertifikat: tc_datenbank_tls = 1), lokal aus."""
	return 1 if frappe.conf.get("tc_datenbank_tls") else 0


def insights_konto_name() -> str:
	return f"{frappe.conf.db_name}_insights"[:80]


def insights_konto(root_passwort: str, root_benutzer: str = "root"):
	"""Legt das Nur-Lese-Konto der Auswertungen an (oder gleicht es ab) und die Datenquelle „Backoffice“ dazu.

	Aufruf: bench --site <site> execute tc_backoffice.einrichtung.apps.insights_konto --kwargs '{"root_passwort": "…"}'
	Das Konto darf nur SELECT auf INSIGHTS_TABELLEN; sein Passwort liegt verschlüsselt in der Datenquelle.
	Nach einer Wiederherstellung aus der Sicherung erneut aufrufen (Konten sind nicht Teil der Sicherung)."""
	import pymysql

	name = frappe.db.get_value("Insights Data Source", {"title": INSIGHTS_QUELLE})
	doc = frappe.get_doc("Insights Data Source", name) if name else frappe.new_doc("Insights Data Source")
	konto, db = insights_konto_name(), frappe.conf.db_name
	eigenes = not doc.is_new() and doc.username == konto
	passwort = (eigenes and doc.get_password(raise_exception=False)) or frappe.generate_hash(length=32)
	verbindung = pymysql.connect(
		host=frappe.conf.db_host or "127.0.0.1", port=int(frappe.conf.db_port or 3306), user=root_benutzer, password=root_passwort
	)
	try:
		with verbindung.cursor() as c:
			c.execute("CREATE USER IF NOT EXISTS %s@'%%' IDENTIFIED BY %s", (konto, passwort))
			c.execute("ALTER USER %s@'%%' IDENTIFIED BY %s", (konto, passwort))
			c.execute("REVOKE ALL PRIVILEGES, GRANT OPTION FROM %s@'%%'", (konto,))
			for tabelle in INSIGHTS_TABELLEN:
				c.execute(f"GRANT SELECT ON `{db}`.`{tabelle}` TO %s@'%%'", (konto,))
		verbindung.commit()
	finally:
		verbindung.close()
	doc.update(
		{
			"title": INSIGHTS_QUELLE,
			"database_type": "MariaDB",
			"host": frappe.conf.db_host or "127.0.0.1",
			"port": str(frappe.conf.db_port or 3306),
			"database_name": db,
			"username": konto,
			"password": passwort,
			"use_ssl": insights_tls(),
			"status": "Active",
		}
	)
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	return doc.name
