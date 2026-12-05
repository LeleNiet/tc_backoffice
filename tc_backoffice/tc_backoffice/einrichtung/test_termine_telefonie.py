"""BO-18: Termine über Microsoft Graph und Anrufe aus sipgate, nur gegen Attrappen."""

from datetime import datetime
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_datetime, nowdate

from tc_backoffice import telefonie, termine
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_rechte import person
from tc_backoffice.einrichtung.test_vertrieb import deal

GEHEIM = "attrappe-geheimnis"
NUMMER_KUNDE = "49300000001"  # erfundene Nummer
NUMMER_WIR = "49300000099"


def antwort(status=200, inhalt=None):
	a = MagicMock()
	a.status_code = status
	a.json.return_value = inhalt or {}
	a.content = b"{}" if inhalt is not None else b""
	return a


def geheimnisse(name):
	return {"graph_geheimnis": "graph-attrappe", "sipgate_geheimnis": GEHEIM}.get(name)


class Grundlage(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()

	def setUp(self):
		frappe.set_user("Administrator")
		self._einstellungen(graph_aktiv=1, sipgate_aktiv=1)
		frappe.cache().delete_value("tc_graph_token")
		p = patch("tc_backoffice.geheimnis.lesen", side_effect=geheimnisse)
		p.start()
		self.addCleanup(p.stop)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def _einstellungen(self, **werte):
		doc = frappe.get_single("TC Einstellungen")
		doc.update(
			{
				"graph_tenant": "mandant-attrappe",
				"graph_client_id": "app-attrappe",
				"graph_postfach": "ae@beispiel.invalid",
				"graph_termin_dauer": 60,
				"graph_tag_beginn": "09:00",
				"graph_tag_ende": "17:00",
				"sipgate_absender": "",
				**werte,
			}
		)
		doc.save(ignore_permissions=True)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")


def kunden_deal(**werte):
	"""Deal mit Kontakt; Frappe CRM übernimmt die E-Mail des Deals aus dem Hauptkontakt."""
	kontakt = (
		frappe.db.get_value("Contact", {"email_id": "kunde@beispiel.invalid"})
		or frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Klara",
				"last_name": "Kunde",
				"email_ids": [{"email_id": "kunde@beispiel.invalid", "is_primary": 1}],
			}
		)
		.insert(ignore_permissions=True)
		.name
	)
	return deal(contacts=[{"contact": kontakt, "is_primary": 1}], **werte)


class TestTermine(Grundlage):
	def _graph(self, termin=None):
		"""Attrappe für Microsoft: Anmeldung und Graph-Aufrufe."""
		anmeldung = patch(
			"tc_backoffice.termine.requests.post",
			return_value=antwort(200, {"access_token": "t", "expires_in": 3600}),
		)
		aufruf = patch(
			"tc_backoffice.termine.requests.request",
			return_value=antwort(
				201,
				termin
				or {"id": "outlook-1", "onlineMeeting": {"joinUrl": "https://teams.beispiel.invalid/l/1"}},
			),
		)
		a, b = anmeldung.start(), aufruf.start()
		self.addCleanup(anmeldung.stop)
		self.addCleanup(aufruf.stop)
		return a, b

	def test_freie_anfaenge_nur_ganz_freie_zeiten(self):
		beginn, ende = datetime(2030, 1, 7, 9), datetime(2030, 1, 7, 12)
		# 9:00 bis 9:30 frei, 9:30 bis 10:00 belegt, ab 10:00 frei (Viertelstunden)
		belegung = "00" + "22" + "00000000"
		anfaenge = termine.freie_anfaenge(belegung, beginn, ende, 60)
		self.assertEqual([z.strftime("%H:%M") for z in anfaenge], ["10:00", "10:30", "11:00"])
		self.assertEqual(termine.freie_anfaenge("", beginn, ende, 60), [])
		# Termin, der nicht ins Raster der Viertelstunden passt, braucht die angebrochene mit
		self.assertEqual(
			[z.strftime("%H:%M") for z in termine.freie_anfaenge("000200000000", beginn, ende, 50)],
			["10:00", "10:30", "11:00"],
		)

	def test_freie_zeiten_aus_outlook(self):
		_, graph = self._graph({"value": [{"availabilityView": "0" * 32}]})
		d = kunden_deal()
		tag = add_days(nowdate(), 7)
		zeiten = termine.freie_zeiten(d.name, tag)
		self.assertEqual(zeiten[0], f"{tag} 09:00:00")
		self.assertEqual(zeiten[-1], f"{tag} 16:00:00")
		methode, url = graph.call_args.args
		self.assertEqual(methode, "POST")
		self.assertTrue(url.endswith("/users/ae@beispiel.invalid/calendar/getSchedule"))
		self.assertEqual(graph.call_args.kwargs["json"]["startTime"]["timeZone"], "Europe/Berlin")

	def test_termin_am_deal_mit_teams_link(self):
		anmeldung, graph = self._graph()
		d = kunden_deal(next_step="", tc_naechster_schritt_datum=None)
		beginn = f"{add_days(nowdate(), 7)} 10:00:00"
		termine.termin_buchen(d.name, beginn, "Teams")
		d.reload()
		self.assertEqual(get_datetime(d.tc_termin), get_datetime(beginn))
		self.assertEqual(d.tc_termin_art, "Teams")
		self.assertEqual(d.tc_teams_link, "https://teams.beispiel.invalid/l/1")
		self.assertEqual(d.tc_termin_kennung, "outlook-1")
		self.assertTrue(d.next_step and d.tc_naechster_schritt_datum)
		methode, url = graph.call_args.args
		daten = graph.call_args.kwargs["json"]
		self.assertEqual((methode, url.rsplit("/", 1)[-1]), ("POST", "events"))
		self.assertTrue(daten["isOnlineMeeting"])
		self.assertEqual(daten["onlineMeetingProvider"], "teamsForBusiness")
		self.assertEqual(daten["attendees"][0]["emailAddress"]["address"], "kunde@beispiel.invalid")
		self.assertEqual(daten["end"]["dateTime"], f"{add_days(nowdate(), 7)}T11:00:00")
		self.assertNotIn("graph-attrappe", str(graph.call_args))  # Geheimnis nur bei der Anmeldung
		self.assertEqual(anmeldung.call_args.kwargs["data"]["client_secret"], "graph-attrappe")

		# Zweite Buchung verschiebt denselben Termin, vor Ort mit Adresse
		termine.termin_buchen(
			d.name, f"{add_days(nowdate(), 8)} 14:00:00", "Vor Ort", ort="Beispielweg 1, 10000 Beispielstadt"
		)
		methode, url = graph.call_args.args
		self.assertEqual((methode, url.rsplit("/", 1)[-1]), ("PATCH", "outlook-1"))
		self.assertFalse(graph.call_args.kwargs["json"]["isOnlineMeeting"])
		d.reload()
		self.assertEqual(d.tc_termin_art, "Vor Ort")
		self.assertEqual(d.tc_teams_link, "")
		self.assertEqual(anmeldung.call_count, 1)  # Token aus dem Cache

	def test_ohne_schalter_kein_aufruf(self):
		_, graph = self._graph()
		self._einstellungen(graph_aktiv=0)
		d = kunden_deal()
		with self.assertRaises(frappe.ValidationError):
			termine.termin_buchen(d.name, f"{add_days(nowdate(), 7)} 10:00:00", "Teams")
		graph.assert_not_called()

	def test_pruefungen_vor_der_buchung(self):
		_, graph = self._graph()
		d = kunden_deal()
		morgen = f"{add_days(nowdate(), 1)} 10:00:00"
		self.assertRaises(frappe.ValidationError, termine.termin_buchen, d.name, morgen, "Vor Ort", ort=" ")
		self.assertRaises(frappe.ValidationError, termine.termin_buchen, d.name, morgen, "Telefon")
		self.assertRaises(
			frappe.ValidationError,
			termine.termin_buchen,
			d.name,
			f"{add_days(nowdate(), -1)} 10:00:00",
			"Teams",
		)
		graph.assert_not_called()

	def test_microsoft_lehnt_ab(self):
		self._graph()
		with patch("tc_backoffice.termine.requests.request", return_value=antwort(403, {})):
			d = kunden_deal()
			with self.assertRaises(frappe.ValidationError):
				termine.termin_buchen(d.name, f"{add_days(nowdate(), 7)} 10:00:00", "Teams")
		d.reload()
		self.assertFalse(d.tc_termin_kennung)

	def test_rechte_sdr_bucht_buchhaltung_nicht(self):
		self._graph()
		sdr, buha = person("sdr", "TC SDR"), person("buha", "TC Buchhaltung")
		d = kunden_deal(deal_owner=sdr)  # Frappe CRM: SDR sehen eigene und zugewiesene Deals
		frappe.set_user(buha)
		self.assertRaises(
			frappe.PermissionError,
			termine.termin_buchen,
			d.name,
			f"{add_days(nowdate(), 7)} 10:00:00",
			"Teams",
		)
		self.assertRaises(frappe.PermissionError, termine.freie_zeiten, d.name, add_days(nowdate(), 7))
		frappe.set_user(sdr)
		termine.termin_buchen(d.name, f"{add_days(nowdate(), 7)} 10:00:00", "Teams")
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("CRM Deal", d.name, "tc_termin_kennung"), "outlook-1")


class TestTelefonie(Grundlage):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.support = person("support", "TC Onboarding und Support")
		cls.sdr = person("sdr", "TC SDR")
		name = "Testträger Telefon"
		cls.kunde = frappe.db.get_value("Customer", {"customer_name": name}) or (
			frappe.get_doc({"doctype": "Customer", "customer_name": name, "customer_type": "Company"})
			.insert(ignore_permissions=True)
			.name
		)
		if not frappe.db.exists("Contact", {"email_id": "anrufer@beispiel.invalid"}):
			frappe.get_doc(
				{
					"doctype": "Contact",
					"first_name": "Anna",
					"last_name": "Anrufer",
					"email_ids": [{"email_id": "anrufer@beispiel.invalid", "is_primary": 1}],
					"phone_nos": [{"phone": f"+{NUMMER_KUNDE}", "is_primary_phone": 1}],
					"links": [{"link_doctype": "Customer", "link_name": cls.kunde}],
				}
			).insert(ignore_permissions=True)

	def setUp(self):
		super().setUp()
		frappe.local.request_ip = "203.0.113.5"
		p = patch("tc_backoffice.telefonie.frappe.publish_realtime")
		self.realtime = p.start()
		self.addCleanup(p.stop)

	def melden(self, **daten):
		frappe.local.form_dict = frappe._dict(
			{"geheimnis": GEHEIM, "from": NUMMER_KUNDE, "to": NUMMER_WIR, "direction": "in", **daten}
		)
		try:
			return telefonie.sipgate_meldung()
		finally:
			frappe.set_user("Administrator")

	def anruf(self, kennung):
		self.melden(event="newCall", callId=kennung)
		return frappe.get_doc("Call Log", kennung)

	def test_anruf_steht_am_kunden_und_fenster_klingelt(self):
		r = self.melden(event="newCall", callId="attrappe-1")
		self.assertEqual(r.status_code, 200)
		self.assertIn(b"onHangup=", r.get_data())
		log = frappe.get_doc("Call Log", "attrappe-1")
		self.assertEqual((log.type, log.status, log.medium), ("Incoming", "Ringing", "sipgate"))
		self.assertEqual(log.customer, self.kunde)
		self.assertIn(("Customer", self.kunde), {(l.link_doctype, l.link_name) for l in log.links})
		empfaenger = {
			c.kwargs["user"] for c in self.realtime.call_args_list if c.args[0] == "show_call_popup"
		}
		self.assertIn(self.support, empfaenger)
		self.assertNotIn(self.sdr, empfaenger)

	def test_ablauf_und_jedes_ereignis_einmal(self):
		self.anruf("attrappe-2")
		self.melden(event="newCall", callId="attrappe-2")  # Wiederholung
		self.assertEqual(frappe.db.count("Call Log", {"id": "attrappe-2"}), 1)
		self.melden(event="answer", callId="attrappe-2")
		self.assertEqual(frappe.db.get_value("Call Log", "attrappe-2", "status"), "In Progress")
		self.melden(event="hangup", callId="attrappe-2", cause="normalClearing")
		log = frappe.get_doc("Call Log", "attrappe-2")
		self.assertEqual(log.status, "Completed")
		self.assertTrue(log.end_time and log.duration is not None)
		ende = log.end_time
		self.melden(event="hangup", callId="attrappe-2", cause="busy")  # Wiederholung ändert nichts
		log.reload()
		self.assertEqual((log.status, log.end_time), ("Completed", ende))

	def test_nicht_angenommen(self):
		self.anruf("attrappe-3")
		self.melden(event="hangup", callId="attrappe-3", cause="cancel")
		self.assertEqual(frappe.db.get_value("Call Log", "attrappe-3", "status"), "No Answer")
		self.anruf("attrappe-4")
		self.melden(event="hangup", callId="attrappe-4", cause="normalClearing")
		self.assertEqual(frappe.db.get_value("Call Log", "attrappe-4", "status"), "No Answer")

	def test_ohne_geheimnis_schalter_oder_absender_nichts(self):
		self.assertEqual(
			self.melden(event="newCall", callId="attrappe-5", geheimnis="falsch").status_code, 403
		)
		self.assertEqual(self.melden(event="newCall", callId="attrappe-5", geheimnis="").status_code, 403)
		self._einstellungen(sipgate_absender="198.51.100.1, 198.51.100.2")
		self.assertEqual(self.melden(event="newCall", callId="attrappe-5").status_code, 403)
		frappe.local.request_ip = "198.51.100.2"
		self.assertEqual(self.melden(event="newCall", callId="attrappe-6").status_code, 200)
		self._einstellungen(sipgate_aktiv=0)
		self.assertEqual(self.melden(event="newCall", callId="attrappe-7").status_code, 403)
		self.assertFalse(frappe.db.exists("Call Log", "attrappe-5"))
		self.assertFalse(frappe.db.exists("Call Log", "attrappe-7"))
		with patch("tc_backoffice.geheimnis.lesen", return_value=None):
			self._einstellungen(sipgate_aktiv=1)
			self.assertEqual(self.melden(event="newCall", callId="attrappe-8", geheimnis="").status_code, 403)

	def test_anruf_wird_ein_ticket(self):
		log = self.anruf("attrappe-9")
		self.melden(event="answer", callId="attrappe-9")
		self.melden(event="hangup", callId="attrappe-9", cause="normalClearing")
		frappe.set_user(self.support)
		ticket = telefonie.ticket_aus_anruf(log.name)
		self.assertEqual(telefonie.ticket_aus_anruf(log.name), ticket)  # zweiter Klick: dasselbe Ticket
		frappe.set_user("Administrator")
		t = frappe.get_doc("HD Ticket", ticket)
		self.assertIn("Anna Anrufer", t.subject)
		self.assertEqual(t.raised_by, "anrufer@beispiel.invalid")
		self.assertEqual(frappe.db.get_value("HD Customer", t.customer, "erpnext_customer"), self.kunde)
		self.assertEqual(t.ticket_type, "Frage")
		log.reload()
		self.assertEqual(log.tc_ticket, ticket)
		self.assertIn(("HD Ticket", ticket), {(l.link_doctype, l.link_name) for l in log.links})
		self.assertIn(("Customer", self.kunde), {(l.link_doctype, l.link_name) for l in log.links})

	def test_rechte_anrufe(self):
		log = self.anruf("attrappe-10")
		self.assertTrue(frappe.has_permission("Call Log", "write", user=self.support))
		self.assertFalse(frappe.has_permission("Call Log", "create", user=self.support))
		self.assertTrue(frappe.has_permission("Call Log", "read", user=self.sdr))
		self.assertFalse(frappe.has_permission("Call Log", "write", user=self.sdr))
		self.assertFalse(frappe.has_permission("Call Log", "read", user=person("buha", "TC Buchhaltung")))
		frappe.set_user(self.sdr)
		self.assertRaises(frappe.PermissionError, telefonie.ticket_aus_anruf, log.name)
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.get_value("Call Log", log.name, "tc_ticket"))


class TestEinstellungenTermine(Grundlage):
	def test_buchbare_zeit_als_hh_mm(self):
		for beginn, ende in (("9 Uhr", "17:00"), ("09:00", "24:00"), ("17:00", "09:00"), ("", "17:00")):
			with self.assertRaises(frappe.ValidationError, msg=(beginn, ende)):
				self._einstellungen(graph_tag_beginn=beginn, graph_tag_ende=ende)
		self._einstellungen(graph_tag_beginn="08:30", graph_tag_ende="18:00")
