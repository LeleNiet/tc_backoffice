from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import meldungen
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import dienst_aktiv

# BO-17, BO-12: Die Felder Bankkonto, Aufwandskonto, Ansprechpartner und Postfach (Links) zögen sonst die Testdaten von ERPNext samt _Test Company nach.
IGNORE_TEST_RECORD_DEPENDENCIES = ["Bank Account", "Account", "Contact", "Email Account"]


class TestTCEinstellungen(IntegrationTestCase):
	def setUp(self):
		self.doc = frappe.get_single("TC Einstellungen")

	def tearDown(self):
		# Die Datenbank rollt zurück, der Cache nicht: sonst sähe einstellungen() danach Testwerte.
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def test_vorgaben_des_plans(self):
		neu = frappe.new_doc("TC Einstellungen")
		self.assertEqual(neu.jahresvertrag_nachlass, 20)
		self.assertEqual(neu.jahresvertrag_monate, 12)
		self.assertEqual(neu.abweichung_vormonat, 30)
		# Freigabe 5.12.2026: Rechnungen und Mahnungen gehen selbst hinaus
		self.assertEqual(neu.versand_aktiv, 1)
		self.assertEqual(neu.mahnung_versenden, 1)
		self.assertEqual(neu.rechnung_obergrenze, 10000)
		for dienst in ("produkt", "documenso", "revolut", "revolut_lastschrift", "graph", "sipgate", "ki"):
			self.assertEqual(neu.get(f"{dienst}_aktiv"), 0, dienst)

	def test_nachlass_grenzen(self):
		self.doc.jahresvertrag_nachlass = 100
		self.assertRaises(frappe.ValidationError, self.doc.save)
		self.doc.reload()
		self.doc.jahresvertrag_nachlass = -1
		self.assertRaises(frappe.ValidationError, self.doc.save)

	def test_obergrenze_und_abweichung(self):
		self.doc.rechnung_obergrenze = 0
		self.assertRaises(frappe.ValidationError, self.doc.save)
		self.doc.reload()
		self.doc.abweichung_vormonat = -1
		self.assertRaises(frappe.ValidationError, self.doc.save)

	def test_laufzeit_mindestens_ein_monat(self):
		self.doc.jahresvertrag_monate = 0
		self.assertRaises(frappe.ValidationError, self.doc.save)

	def test_lastschrift_braucht_revolut(self):
		self.doc.revolut_aktiv = 0
		self.doc.revolut_lastschrift_aktiv = 1
		self.assertRaises(frappe.ValidationError, self.doc.save)

	def test_schalter(self):
		self.doc.produkt_aktiv = 1
		self.doc.save()
		self.assertTrue(dienst_aktiv("produkt"))
		self.doc.produkt_aktiv = 0
		self.doc.save()
		self.assertFalse(dienst_aktiv("produkt"))

	def test_raven_ohne_kanal_meldet_nichts(self):
		self.doc.raven_kanal = ""
		self.doc.save()
		self.assertFalse(meldungen.raven_melden("Test"))

	def test_raven_meldung(self):
		kanal = frappe.db.get_value("Raven Channel", {"channel_name": "tc-test-alarme"}, "name")
		if not kanal:
			# Raven ordnet jeden Kanal einem Arbeitsbereich zu.
			bereich = frappe.db.get_value("Raven Workspace", {}, "name") or frappe.get_doc(
				{"doctype": "Raven Workspace", "workspace_name": "TC Test", "type": "Public"}
			).insert(ignore_permissions=True).name
			kanal = frappe.get_doc(
				{"doctype": "Raven Channel", "channel_name": "tc-test-alarme", "type": "Public", "workspace": bereich}
			).insert(ignore_permissions=True).name
		self.doc.raven_kanal = "tc-test-alarme"
		self.doc.save()
		self.assertTrue(meldungen.raven_melden("Testmeldung aus TC"))
		self.assertTrue(frappe.db.exists("Raven Message", {"channel_id": kanal, "text": "Testmeldung aus TC"}))

	def test_herzschlag(self):
		self.doc.uptime_kuma_url = ""
		self.doc.save()
		self.assertFalse(meldungen.herzschlag())
		self.doc.uptime_kuma_url = "https://kuma.invalid/api/push/abc"
		self.doc.save()
		with patch("tc_backoffice.meldungen.requests.get") as get:
			get.return_value.ok = True
			self.assertTrue(meldungen.herzschlag())
			get.assert_called_once()
			self.assertEqual(get.call_args.kwargs["params"]["status"], "up")
