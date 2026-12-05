"""BO-15: ganzer Weg von der Fälligkeit über Erinnerung, 1. und 2. Mahnung, Vorschlag und Freigabe bis
zur Aufhebung nach Zahlung. Zeitpunkte über den Stichtag des Laufs; die Rechnung liegt echt in der
Vergangenheit, damit ERPNext sie als überfällig führt."""

import os
from unittest.mock import patch

import frappe
from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, getdate, nowdate

from tc_backoffice import mahnung, produkt
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, sim
from tc_backoffice.einrichtung.test_rechte import person
from tc_backoffice.einrichtung.test_wechsel import mandant, status


def rechnung(kunde: str, tage_zurueck: int = 60, menge: int = 1234, preis: float = 0.21):
	si = frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"customer": kunde,
			"company": firma(),
			"posting_date": add_days(nowdate(), -tage_zurueck),
			"set_posting_time": 1,
			"currency": "EUR",
			"taxes_and_charges": frappe.db.get_value(
				"Sales Taxes and Charges Template", {"company": firma(), "is_default": 1}, "name"
			),
			"items": [{"item_code": "UE-BASIC", "qty": menge, "rate": preis}],
		}
	)
	si.set_missing_values()
	si.set_taxes()
	si.insert(ignore_permissions=True)
	si.submit()
	return si


def postausgang():
	"""Ausgehendes Mailkonto für die Warteschlange; im Test sendet Frappe nichts."""
	if frappe.db.exists("Email Account", {"default_outgoing": 1, "enable_outgoing": 1}):
		return
	konto = frappe.get_doc(
		{
			"doctype": "Email Account",
			"email_account_name": "TC Test Ausgang",
			"email_id": "noreply@beispiel.invalid",
			"enable_outgoing": 1,
			"default_outgoing": 1,
			"smtp_server": "localhost",
			"no_smtp_authentication": 1,
		}
	)
	konto.flags.ignore_validate = True
	konto.db_insert()


def zahlen(si_name: str):
	pe = get_payment_entry("Sales Invoice", si_name)
	pe.reference_no, pe.reference_date = "TEST", nowdate()
	pe.insert(ignore_permissions=True)
	pe.submit()
	return pe


def mahnungen(si_name: str) -> list:
	"""Mahnungen zur Rechnung in der Reihenfolge der Stufen."""
	namen = frappe.get_all(
		"Overdue Payment", filters={"sales_invoice": si_name, "parenttype": "Dunning"}, pluck="parent"
	)
	return [
		frappe.get_doc("Dunning", n)
		for n in frappe.get_all(
			"Dunning",
			filters={"name": ["in", namen], "docstatus": ["<", 2]},
			order_by="posting_date asc, creation asc",
			pluck="name",
		)
	]


def stufe(doc) -> str:
	return frappe.db.get_value("Dunning Type", doc.dunning_type, "dunning_type")


def letzter_auftrag(kunde: str) -> str:
	return frappe.get_all(
		"TC Produktauftrag", filters={"kunde": kunde}, order_by="creation desc", limit=1, pluck="name"
	)[0]


class TestMahnung(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.betreuer = person("gf1", "TC Geschäftsführung")
		cls.gruender = person("gf2", "TC Geschäftsführung")
		cls.support = person("support", "TC Onboarding und Support")
		cls.buchhaltung = person("buha", "TC Buchhaltung")
		postausgang()

	def setUp(self):
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		felder = ("produkt_aktiv", "produkt_url", "mahnung_aktiv", "mahnung_versenden", "mahnung_anruf_pflicht")
		e = frappe.get_single("TC Einstellungen")
		self.vorher = {f: e.get(f) for f in felder}
		self._einstellen(
			produkt_aktiv=1,
			produkt_url=SIM + "/api/betreiber/v1",
			mahnung_aktiv=1,
			mahnung_versenden=0,
			mahnung_anruf_pflicht=1,
		)
		sim("/sim/zuruecksetzen", {"anzahl": 0})

	def tearDown(self):
		frappe.set_user("Administrator")
		self.umgebung.stop()
		self._einstellen(**self.vorher)
		sim("/sim/zuruecksetzen")

	def _einstellen(self, **werte):
		doc = frappe.get_single("TC Einstellungen")
		doc.update(werte)
		doc.save()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def _lauf(self, si, tag) -> list[str]:
		"""Mahnlauf am Stichtag, nur die Mahnungen dieser Rechnung."""
		eigene = {m.name for m in mahnungen(si.name)}
		mahnung.mahnlauf(tag)
		return [m.name for m in mahnungen(si.name) if m.name not in eigene]

	def _bis_zur_zweiten_mahnung(self, si) -> getdate:
		faellig = getdate(si.due_date)
		for tag in (add_days(faellig, 1), add_days(faellig, 15), add_days(faellig, 29)):
			(neu,) = self._lauf(si, tag)
			frappe.get_doc("Dunning", neu).submit()
		return faellig

	# --- Einrichtung ---

	def test_einrichtung_legt_drei_mahnarten_ohne_gebuehr_an(self):
		for i, titel in enumerate(mahnung.STUFEN, 1):
			art = frappe.get_doc("Dunning Type", mahnung.mahnart(i))
			self.assertEqual(
				(art.dunning_type, flt(art.dunning_fee), flt(art.rate_of_interest)), (titel, 0, 0)
			)
			self.assertTrue(art.dunning_letter_text[0].body_text)
		einrichten()  # wiederholbar
		self.assertEqual(
			frappe.db.count("Dunning Type", {"dunning_type": ["in", mahnung.STUFEN], "company": firma()}), 3
		)

	# --- Ganzer Weg ---

	def test_ganzer_weg_bis_zur_aufhebung_nach_zahlung(self):
		k, nummer = mandant("Testträger Mahnung", "mahnung", "basic")
		frappe.db.set_value(
			"Customer", k, {"account_manager": self.betreuer, "email_id": "buchhaltung@beispiel.invalid"}
		)
		si = rechnung(k)
		faellig = getdate(si.due_date)
		self.assertEqual(faellig, getdate(add_days(si.posting_date, 14)), "Zahlungsziel 14 Tage")

		# Am Fälligkeitstag noch nichts, am Tag danach die Zahlungserinnerung als Entwurf
		self.assertEqual(self._lauf(si, faellig), [])
		(erinnerung,) = self._lauf(si, add_days(faellig, 1))
		erinnerung = frappe.get_doc("Dunning", erinnerung)
		self.assertEqual((stufe(erinnerung), erinnerung.docstatus), ("TC Zahlungserinnerung", 0))
		# Cent-genau: offen ist die ganze Rechnung, ohne Gebühr und Zinsen
		self.assertEqual(flt(erinnerung.total_outstanding, 2), flt(si.outstanding_amount, 2))
		self.assertEqual(flt(erinnerung.grand_total, 2), flt(si.grand_total, 2))
		self.assertEqual(flt(erinnerung.dunning_amount, 2), 0)
		self.assertIn("entgangen", erinnerung.body_text)
		# Solange der Entwurf liegt, kommt keine weitere Stufe
		self.assertEqual(self._lauf(si, add_days(faellig, 40)), [])
		erinnerung.submit()

		# 1. Mahnung 14 Tage nach der Erinnerung, nicht früher
		self.assertEqual(self._lauf(si, add_days(faellig, 14)), [])
		(erste,) = self._lauf(si, add_days(faellig, 15))
		erste = frappe.get_doc("Dunning", erste)
		self.assertEqual((stufe(erste), erste.overdue_payments[0].dunning_level), ("TC 1. Mahnung", 2))
		erste.submit()

		# 2. Mahnung: mit Schalter gebucht und per E-Mail gesendet
		self._einstellen(mahnung_versenden=1)
		(zweite,) = self._lauf(si, add_days(faellig, 29))
		zweite = frappe.get_doc("Dunning", zweite)
		self.assertEqual((stufe(zweite), zweite.docstatus, zweite.status), ("TC 2. Mahnung", 1, "Unresolved"))
		self.assertTrue(
			frappe.db.exists(
				"Communication",
				{
					"reference_doctype": "Dunning",
					"reference_name": zweite.name,
					"recipients": ["like", "%buchhaltung@beispiel.invalid%"],
				},
			)
		)
		# Vorschlag erst nach der Frist der 2. Mahnung
		mahnung.mahnlauf(add_days(faellig, 29 + 13))
		self.assertFalse(frappe.db.exists(mahnung.VORSCHLAG, {"kunde": k}))
		mahnung.mahnlauf(add_days(faellig, 29 + 14))
		v = frappe.get_doc(mahnung.VORSCHLAG, {"kunde": k})
		self.assertEqual((v.status, v.mahnung, v.betreut_von), ("Offen", zweite.name, self.betreuer))
		self.assertEqual(flt(v.offener_betrag, 2), flt(si.outstanding_amount, 2))
		# Keine 4. Stufe und je Kunde nur ein offener Vorschlag
		self.assertEqual(self._lauf(si, add_days(faellig, 80)), [])
		self.assertEqual(frappe.db.count(mahnung.VORSCHLAG, {"kunde": k}), 1)

		# Freigabe: nicht der Support, nicht der Betreuer, nicht ohne Anruf
		frappe.set_user(self.support)
		self.assertRaises(frappe.PermissionError, mahnung.freigeben, v.name)
		frappe.set_user(self.betreuer)
		self.assertRaises(frappe.PermissionError, mahnung.freigeben, v.name)
		frappe.set_user(self.gruender)
		self.assertRaises(frappe.ValidationError, mahnung.freigeben, v.name)
		frappe.set_user(self.support)
		mahnung.anruf_vermerken(v.name, "Einschränkung angekündigt")
		frappe.set_user(self.gruender)
		auftrag = mahnung.freigeben(v.name, "Keine Zahlung trotz Anruf")
		frappe.set_user("Administrator")
		self.assertEqual(ausfuehren(auftrag).status, "Erledigt")
		self.assertEqual((status(nummer).zustand, status(nummer).grund), ("nur_lesen", "zahlungsverzug"))
		v.reload()
		self.assertEqual(
			(v.status, v.entschieden_von, v.anruf_von), ("Freigegeben", self.gruender, self.support)
		)
		verlauf = frappe.get_all(
			"TC Einschraenkung", filters={"kunde": k}, fields=["aktion", "grund", "ausgeloest_von", "anlass"]
		)
		self.assertEqual(
			[(e.aktion, e.grund, e.ausgeloest_von) for e in verlauf],
			[("Einschränken", "zahlungsverzug", self.gruender)],
		)
		self.assertIn(v.name, verlauf[0].anlass)
		# Einmal entschieden ist entschieden
		frappe.set_user(self.gruender)
		self.assertRaises(frappe.ValidationError, mahnung.freigeben, v.name)
		frappe.set_user("Administrator")

		# Zahlung: Mahnungen erledigt, Einschränkung wegen Zahlungsverzug aufgehoben
		zahlen(si.name)
		self.assertEqual({m.status for m in mahnungen(si.name)}, {"Resolved"})
		aufhebung = letzter_auftrag(k)
		self.assertNotEqual(aufhebung, auftrag)
		self.assertEqual(ausfuehren(aufhebung).status, "Erledigt")
		self.assertEqual(status(nummer).zustand, "aktiv")
		self.assertEqual(
			frappe.get_all("TC Einschraenkung", filters={"kunde": k, "aktion": "Aufheben"}, pluck="grund"),
			["zahlungsverzug"],
		)

	def test_zahlung_erledigt_offenen_vorschlag_ohne_einschraenkung(self):
		k, _nummer = mandant("Testträger Zahlt rechtzeitig", "zahlt", "basic")
		si = rechnung(k, menge=777, preis=0.19)
		faellig = self._bis_zur_zweiten_mahnung(si)
		mahnung.mahnlauf(add_days(faellig, 29 + 14))
		v = frappe.get_doc(mahnung.VORSCHLAG, {"kunde": k})
		self.assertEqual(v.status, "Offen")
		zahlen(si.name)
		v.reload()
		self.assertEqual(v.status, "Erledigt")
		self.assertFalse(frappe.db.exists("TC Einschraenkung", {"kunde": k}))

	def test_ablehnen_nur_mit_begruendung(self):
		k, _nummer = mandant("Testträger Abgelehnt", "abgelehnt", "basic")
		si = rechnung(k, menge=100, preis=0.2)
		faellig = self._bis_zur_zweiten_mahnung(si)
		mahnung.mahnlauf(add_days(faellig, 29 + 14))
		v = frappe.get_doc(mahnung.VORSCHLAG, {"kunde": k})
		frappe.set_user(self.buchhaltung)
		self.assertRaises(frappe.PermissionError, mahnung.ablehnen, v.name, "Kulanz")
		frappe.set_user(self.gruender)
		self.assertRaises(frappe.ValidationError, mahnung.ablehnen, v.name, " ")
		mahnung.ablehnen(v.name, "Zahlung zugesagt")
		frappe.set_user("Administrator")
		v.reload()
		self.assertEqual((v.status, v.begruendung), ("Abgelehnt", "Zahlung zugesagt"))
		self.assertFalse(frappe.db.exists("TC Einschraenkung", {"kunde": k}))
		# Zur selben 2. Mahnung kein neuer Vorschlag
		mahnung.mahnlauf(add_days(faellig, 60))
		self.assertEqual(frappe.db.count(mahnung.VORSCHLAG, {"kunde": k}), 1)

	def test_rueckgabe_setzt_die_stufe_von_vorher_fort(self):
		k, _nummer = mandant("Testträger Rückgabe", "rueckgabe", "basic")
		si = rechnung(k, menge=500, preis=0.23)
		faellig = getdate(si.due_date)
		(erinnerung,) = self._lauf(si, add_days(faellig, 1))
		frappe.get_doc("Dunning", erinnerung).submit()
		pe = zahlen(si.name)
		self.assertEqual(frappe.db.get_value("Dunning", erinnerung, "status"), "Resolved")
		# Rückgabe: Zahlung storniert, die Rechnung ist wieder offen
		pe.cancel()
		self.assertEqual(frappe.db.get_value("Dunning", erinnerung, "status"), "Unresolved")
		(naechste,) = self._lauf(si, add_days(faellig, 15))
		self.assertEqual(stufe(frappe.get_doc("Dunning", naechste)), "TC 1. Mahnung")

	def test_ohne_schalter_kein_lauf(self):
		k, _nummer = mandant("Testträger Aus", "aus", "basic")
		si = rechnung(k, menge=10, preis=0.2)
		self._einstellen(mahnung_aktiv=0)
		self.assertEqual(self._lauf(si, add_days(si.due_date, 1)), [])
		self._einstellen(mahnung_aktiv=1)

	def test_rechte_vorschlag_nur_lesen_und_kein_anlegen(self):
		from tc_backoffice.einrichtung.test_rechte import darf

		for user in (self.gruender, self.support, self.buchhaltung):
			self.assertTrue(darf(user, mahnung.VORSCHLAG))
			for art in ("write", "create", "delete"):
				self.assertFalse(darf(user, mahnung.VORSCHLAG, art), (user, art))
		vertrieb = person("ae", "TC Vertrieb (AE)")
		self.assertFalse(darf(vertrieb, mahnung.VORSCHLAG))
		frappe.set_user(vertrieb)
		self.assertRaises(frappe.PermissionError, mahnung.anruf_vermerken, "TC-EV-00000", "x")
		frappe.set_user("Administrator")
		self.assertTrue(darf(self.support, "Dunning"))
		self.assertFalse(darf(self.support, "Dunning", "create"))
		self.assertTrue(darf(self.buchhaltung, "Dunning", "submit"))

	def test_gescheitertes_senden_laesst_die_mahnung_gebucht(self):
		k, _nummer = mandant("Testträger Ohne Versand", "ohneversand", "basic")
		frappe.db.set_value("Customer", k, "email_id", "rechnung@beispiel.invalid")
		si = rechnung(k, menge=20, preis=0.2)
		self._einstellen(mahnung_versenden=1)
		with patch.object(mahnung, "_senden", side_effect=frappe.OutgoingEmailError):
			(neu,) = self._lauf(si, add_days(si.due_date, 1))
		self.assertEqual(frappe.db.get_value("Dunning", neu, "docstatus"), 1)
		self.assertTrue(
			frappe.db.exists(
				"Comment",
				{"reference_doctype": "Dunning", "reference_name": neu, "content": ["like", "%von Hand%"]},
			)
		)
