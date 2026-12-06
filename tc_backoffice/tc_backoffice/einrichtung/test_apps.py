"""Grundeinrichtung der übrigen Apps nach dem Plan (einrichtung/apps.py)."""

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice.einrichtung import apps, einrichten
from tc_backoffice.einrichtung.grunddaten import firma


class TestApps(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()

	def test_zweimal_ohne_dubletten(self):
		dts = ("Holiday", "Leave Type", "Expense Claim Type", "Asset Category", "Working Time Policy", "Raven Channel", "Insights Query", "Insights Dashboard")
		vorher = {dt: frappe.db.count(dt) for dt in dts if frappe.db.exists("DocType", dt)}
		einrichten()
		self.assertEqual(vorher, {dt: frappe.db.count(dt) for dt in vorher})

	def test_feiertage_am_sitz_fuer_die_firma(self):
		self.assertEqual(frappe.db.get_value("Company", firma(), "default_holiday_list"), apps.FEIERTAGE)
		tage = {str(d) for d in frappe.get_all("Holiday", filters={"parent": apps.FEIERTAGE}, pluck="holiday_date")}
		self.assertIn("2027-01-01", tage)  # Neujahr
		self.assertIn("2027-10-03", tage)  # Tag der Deutschen Einheit
		self.assertIn("2027-01-02", tage)  # Samstag
		self.assertNotIn("2027-01-04", tage)  # Montag
		if frappe.db.exists("DocType", "HD Service Level Agreement"):
			for sla in frappe.get_all("HD Service Level Agreement", filters={"default_sla": 1}, pluck="name"):
				self.assertEqual(frappe.db.get_value("HD Service Level Agreement", sla, "holiday_list"), apps.FEIERTAGE)

	def test_hr_urlaub_auslagen_anlagen_arbeitszeit(self):
		for name, _w in apps.URLAUBSARTEN:
			self.assertTrue(frappe.db.exists("Leave Type", name))
		self.assertTrue(frappe.db.get_value("Leave Type", "Unbezahlter Urlaub", "is_lwp"))
		for name, nummer in apps.AUSLAGENARTEN:
			konto = frappe.db.get_value("Expense Claim Account", {"parent": name, "company": firma()}, "default_account")
			self.assertEqual(frappe.db.get_value("Account", konto, "account_number"), nummer)
		for name, nummer, monate in apps.ANLAGEN:
			kat = frappe.get_doc("Asset Category", name)
			self.assertEqual(frappe.db.get_value("Account", kat.accounts[0].fixed_asset_account, "account_number"), nummer)
			self.assertEqual(kat.finance_books[0].total_number_of_depreciations, monate)
		if frappe.db.exists("DocType", "Working Time Policy"):
			regel = frappe.get_doc("Working Time Policy", apps.ARBEITSZEITREGEL)
			self.assertEqual(regel.max_productive_time_per_day, 10 * apps.STUNDE)
			self.assertEqual(regel.min_rest_between_days, 11 * apps.STUNDE)

	def test_anmeldung_passkeys_nur_als_zweiter_faktor(self):
		if not frappe.db.exists("DocType", "Passkey Settings"):
			self.skipTest("Passkeys nicht installiert")
		self.assertEqual(frappe.db.get_single_value("Passkey Settings", "login_with_passkey"), 0)
		self.assertEqual(frappe.db.get_single_value("Passkey Settings", "passkey_2fa_allow_otp_fallback"), 0)
		self.assertEqual(frappe.db.get_single_value("Passkey Settings", "passkey_sign_count_hard_fail"), 1)
		self.assertEqual(frappe.db.get_single_value("Passkey Settings", "passkey_allow_first_enrollment_on_external_login"), 0)

	def test_zwei_faktor_ausser_im_entwicklermodus(self):
		from unittest import mock

		with mock.patch.dict(frappe.conf, {"developer_mode": 1}):
			self.assertFalse(apps.zwei_faktor_erzwingen())
		with mock.patch.dict(frappe.conf, {"developer_mode": 0}):
			self.assertTrue(apps.zwei_faktor_erzwingen())

	def test_raven_kanal(self):
		if frappe.db.exists("DocType", "Raven Channel"):
			kanal = frappe.db.get_single_value("TC Einstellungen", "raven_kanal")
			self.assertTrue(frappe.db.exists("Raven Channel", {"channel_name": kanal, "is_archived": 0}))

	def test_keine_beispieldaten_und_kein_portal(self):
		for konto in apps.LMS_BEISPIELKONTEN:
			self.assertFalse(frappe.db.get_value("User", konto, "enabled"), konto)
		if frappe.db.exists("DocType", "LMS Course"):
			self.assertFalse(frappe.db.exists("LMS Course", {"title": "A guide to Frappe Learning", "published": 1}))
		if frappe.db.exists("DocType", "LMS Settings"):
			self.assertEqual(frappe.db.get_single_value("LMS Settings", "allow_guest_access"), 0)
		if frappe.db.exists("DocType", "HD Settings"):
			self.assertEqual(frappe.db.get_single_value("HD Settings", "public_knowledge_base"), 0)
			self.assertEqual(frappe.db.get_single_value("HD Settings", "default_ticket_type"), apps.HD_STANDARD_TICKETART)
			for team in apps.HD_DEMO_TEAMS:
				self.assertFalse(frappe.db.exists("HD Team", team))

	def test_helpdesk_ohne_einfuehrung(self):
		"""Die englische Einführung „Getting started“ von Helpdesk ist für alle erledigt, andere Apps bleiben."""
		status = frappe.parse_json(frappe.db.get_value("User", "Administrator", "onboarding_status"))
		schritte = {s["name"]: s["completed"] for s in status[apps.HD_EINFUEHRUNG]}
		self.assertEqual(set(schritte), set(apps.HD_EINFUEHRUNG_SCHRITTE))
		self.assertTrue(all(schritte.values()))
		neu = apps._hd_einfuehrung_status('{"frappecrm_onboarding_status": [{"name": "x", "completed": false}]}')
		self.assertEqual(neu["frappecrm_onboarding_status"], [{"name": "x", "completed": False}])
		self.assertTrue(all(s["completed"] for s in neu[apps.HD_EINFUEHRUNG]))
		konto = frappe.new_doc("User")
		apps.hd_einfuehrung_aus(konto)
		self.assertTrue(all(s["completed"] for s in frappe.parse_json(konto.onboarding_status)[apps.HD_EINFUEHRUNG]))
		# Nach jeder Aktualisierung auch für Konten, die vor der Einrichtung entstanden sind
		self.assertIn("tc_backoffice.einrichtung.apps.hd_einfuehrung_alle", frappe.get_hooks("after_migrate"))
		alt = frappe.db.get_value("User", "Administrator", "onboarding_status")
		frappe.db.set_value("User", "Administrator", "onboarding_status", None, update_modified=False)
		try:
			apps.hd_einfuehrung_alle()
			status = frappe.parse_json(frappe.db.get_value("User", "Administrator", "onboarding_status"))
			self.assertTrue(all(s["completed"] for s in status[apps.HD_EINFUEHRUNG]))
		finally:
			frappe.db.set_value("User", "Administrator", "onboarding_status", alt, update_modified=False)

	def _insights_quelle(self):
		if not frappe.db.exists("DocType", "Insights Query"):
			self.skipTest("Insights nicht installiert")
		quelle = frappe.db.get_value("Insights Data Source", {"title": apps.INSIGHTS_QUELLE})
		if not quelle:
			self.skipTest("Konto der Auswertungen nicht angelegt (insights_konto braucht das Root-Passwort)")
		return frappe.get_doc("Insights Data Source", quelle)

	def test_insights_kennzahlen(self):
		quelle = self._insights_quelle()
		self.assertEqual(quelle.status, "Active")
		for titel in apps.DASHBOARDS:
			self.assertTrue(frappe.db.exists("Insights Dashboard", {"title": titel}))
		abfrage = frappe.get_doc("Insights Query", {"title": "TC Kunden"})
		ergebnis = abfrage.fetch_results()
		self.assertEqual(ergebnis[0][0]["label"], "Kunden")
		self.assertEqual(ergebnis[1][0], frappe.db.count("Customer", {"disabled": 0}))

	def test_insights_liest_nur_freigegebene_tabellen(self):
		import pymysql

		quelle = self._insights_quelle()
		self.assertEqual(quelle.username, apps.insights_konto_name())
		self.assertNotEqual(quelle.username, frappe.conf.db_name)
		self.assertEqual(quelle.use_ssl, apps.insights_tls())
		verbindung = pymysql.connect(
			host=quelle.host, port=int(quelle.port), user=quelle.username,
			password=quelle.get_password(), database=quelle.database_name,
		)
		try:
			with verbindung.cursor() as c:
				for tabelle in apps.INSIGHTS_TABELLEN:
					c.execute(f"SELECT COUNT(*) FROM `{tabelle}`")
				for tabelle in ("__Auth", "tabUser", "tabTC Einstellungen", "tabSingles"):
					with self.assertRaises(pymysql.err.OperationalError, msg=tabelle):
						c.execute(f"SELECT 1 FROM `{tabelle}` LIMIT 1")
				with self.assertRaises(pymysql.err.OperationalError):
					c.execute("UPDATE `tabCustomer` SET customer_name = customer_name WHERE 1 = 0")
		finally:
			verbindung.close()

	def test_hell_dunkel_im_desk_gilt_fuer_crm_helpdesk_und_lernen(self):
		"""Meldung 6.12.2026: Das CRM erschien dunkel, obwohl im Desk „Hell“ gewählt war. CRM, Helpdesk und Lernen merken
		sich Hell/Dunkel im Browser und folgen sonst dem Betriebssystem. Der Desk schreibt seine Wahl in deren Schlüssel."""
		import os

		eingebunden = [pfad for pfad in frappe.get_hooks("app_include_js") if "/tc_backoffice/js/farbschema.js" in pfad]
		self.assertEqual(len(eingebunden), 1)
		self.assertIn("?v=", eingebunden[0])  # neuer Stand der Datei, neue Adresse: kein alter Stand aus dem Zwischenspeicher
		skript = open(os.path.join(frappe.get_app_path("tc_backoffice"), "public", "js", "farbschema.js"), encoding="utf-8").read()
		# die drei Einstellungen des Benutzers (User.desk_theme) in den Werten der anderen Oberflächen
		wahl = [w.lower() for w in frappe.get_meta("User").get_field("desk_theme").options.split("\n") if w]
		self.assertEqual(sorted(wahl), ["automatic", "dark", "light"])
		for desk, andere in (("light", "light"), ("dark", "dark"), ("automatic", "system")):
			self.assertIn(f'{desk}: "{andere}"', skript)
		for schluessel in ("theme", "themePreference"):
			self.assertIn(f'"{schluessel}"', skript)
		self.assertIn("data-theme-mode", skript)
