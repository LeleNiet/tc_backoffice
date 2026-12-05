from decimal import Decimal

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from tc_backoffice import vertrieb
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_rechte import person


def lead(**werte):
	doc = {
		"doctype": "CRM Lead",
		"organization": "Testträger Nord",
		"first_name": "Erika",
		"last_name": "Beispiel",
		"email": "erika@traeger-nord.invalid",
		"tc_ansprechpartner_funktion": "Geschäftsführung",
		"source": "Empfehlung",
		"tc_standorte": 3,
		"status": "Neu",
	}
	doc.update(werte)
	return frappe.get_doc(doc).insert(ignore_permissions=True)


def deal(**werte):
	doc = {"doctype": "CRM Deal", "organization_name": "Testträger Nord", "email": "deal@traeger-nord.invalid", "status": "Termin"}
	doc.update(
		{
			"tc_termin": f"{add_days(nowdate(), 3)} 10:00:00",
			"tc_termin_art": "Teams",
			"tc_erwartung": "Weniger Papier",
			"next_step": "Demo",
			"tc_naechster_schritt_datum": add_days(nowdate(), 3),
		}
	)
	doc.update(werte)
	return frappe.get_doc(doc).insert(ignore_permissions=True)


class TestVertrieb(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()

	def test_lead_ohne_pflichtfelder_nicht_qualifiziert(self):
		doc = lead(email="a@traeger-nord.invalid")
		doc.status = "Qualifiziert"
		self.assertRaises(frappe.ValidationError, doc.save)
		doc.reload()
		doc.update({"status": "Qualifiziert", "tc_teilnehmer_ca": 120, "tc_azav_pilot": "Ja", "tc_entscheider": "GF", "tc_zeitrahmen": "Q1"})
		doc.save()
		self.assertEqual(doc.status, "Qualifiziert")

	def test_dublette_per_email_wird_abgewiesen(self):
		lead(email="dublette@traeger-nord.invalid")
		self.assertRaises(frappe.DuplicateEntryError, lead, email="dublette@traeger-nord.invalid", organization="Anderer Träger")

	def test_zuweisung_reihum(self):
		person("sdr-a", "TC SDR")
		person("sdr-b", "TC SDR")
		besitzer = [lead(email=f"reihum{i}@traeger.invalid", organization=f"Reihum {i}").reload().lead_owner for i in range(2)]
		self.assertTrue(all(besitzer))
		self.assertNotEqual(besitzer[0], besitzer[1])

	def test_deal_ohne_pflichtfelder_nicht_weiter(self):
		doc = deal()
		doc.status = "Demo"
		self.assertRaises(frappe.ValidationError, doc.save)
		doc.reload()
		doc.update({"status": "Demo", "tc_einwaende": "Preis", "tc_wettbewerber": "keiner", "tc_entscheidungsweg": "GF allein"})
		doc.save()
		self.assertEqual(doc.status, "Demo")

	def test_kein_deal_ohne_naechsten_schritt(self):
		doc = deal()
		doc.tc_naechster_schritt_datum = None
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_vertrag_braucht_vertretungsbefugnis(self):
		doc = deal(tc_einwaende="x", tc_wettbewerber="y", tc_entscheidungsweg="z")
		doc.update(self._vertrag())
		doc.tc_vertretung_geprueft = 0
		doc.status = "Vertrag"
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_preisrechner_cent_genau(self):
		monat = vertrieb.preisrechner("premium", "Monat", 37, 12.35)
		# 37 × 12,35 × 0,30 = 137,0850 → 137,09
		self.assertEqual(Decimal(str(monat["tc_monatswert"])), Decimal("137.09"))
		jahr = vertrieb.preisrechner("premium", "Jahr", 37, 12.35)
		# mit 20 % Nachlass: 109,668 → 109,67
		self.assertEqual(Decimal(str(jahr["tc_monatswert"])), Decimal("109.67"))
		self.assertEqual(Decimal(str(jahr["tc_monatswert_niedrig"])), Decimal("82.25"))
		self.assertEqual(Decimal(str(jahr["tc_monatswert_hoch"])), Decimal("137.09"))

	def test_durchlauf_lead_bis_gewonnen(self):
		"""Erfundener Träger von Lead bis Vertrag, dann Gewonnen mit Onboarding-Projekt."""
		l = lead(organization="Testträger Süd", email="kontakt@traeger-sued.invalid")
		l.update({"status": "Qualifiziert", "tc_teilnehmer_ca": 80, "tc_azav_pilot": "Nein", "tc_entscheider": "GF", "tc_zeitrahmen": "sofort"})
		l.save()
		d = deal(organization_name="Testträger Süd", lead=l.name, email="kontakt@traeger-sued.invalid")
		self.assertTrue(frappe.db.exists("CRM Task", {"reference_docname": d.name, "title": "Vorbereitung"}))
		d.update({"status": "Demo", "tc_einwaende": "Umstieg", "tc_wettbewerber": "keiner", "tc_entscheidungsweg": "GF"})
		d.save()
		d.update({"status": "Angebot", "tc_paket": "basic", "tc_laufzeit": "Jahr", "tc_teilnehmer": 80, "tc_ue_je_teilnehmer": 10})
		d.save()
		self.assertEqual(Decimal(str(d.tc_monatswert)), Decimal("128.00"))
		d.update({"status": "Vertrag", **self._vertrag()})
		d.save()
		self.assertEqual(d.tc_einrichtung_email, d.tc_unterzeichner_email)
		d.status = "Gewonnen"
		d.save()
		self.assertTrue(frappe.db.exists("Project", {"project_name": "Onboarding " + (d.organization or d.name)}))

	def test_verloren_mit_grund_und_wiedervorlage(self):
		doc = deal()
		doc.status = "Verloren"
		self.assertRaises(frappe.ValidationError, doc.save)
		doc.reload()
		doc.update({"status": "Verloren", "lost_reason": "Preis", "tc_wiedervorlage": add_days(nowdate(), 90)})
		doc.save()
		self.assertTrue(frappe.db.exists("CRM Task", {"reference_docname": doc.name, "title": "Wiedervorlage"}))

	def test_helpdesk_kunde_und_kontakt(self):
		kunde = frappe.get_doc({"doctype": "Customer", "customer_name": "Testträger Helpdesk", "customer_type": "Company"}).insert(ignore_permissions=True)
		hd = frappe.db.get_value("HD Customer", {"erpnext_customer": kunde.name}, "name")
		self.assertEqual(hd, "Testträger Helpdesk")
		kontakt = frappe.get_doc(
			{"doctype": "Contact", "first_name": "Max", "email_ids": [{"email_id": "max@traeger-hd.invalid", "is_primary": 1}], "links": [{"link_doctype": "Customer", "link_name": kunde.name}]}
		).insert(ignore_permissions=True)
		self.assertIn(("HD Customer", hd), {(l.link_doctype, l.link_name) for l in kontakt.links})
		for art in ("Frage", "Fehler", "Rechnung", "Wunsch", "Kündigung"):
			self.assertTrue(frappe.db.exists("HD Ticket Type", art))

	def test_projektvorlagen(self):
		self.assertTrue(frappe.db.exists("Project Template", "Onboarding Start leer"))
		self.assertTrue(frappe.db.exists("Project Template", "Onboarding Datenübernahme"))
		self.assertTrue(frappe.db.exists("Web Form", {"route": "anfrage", "doc_type": "CRM Lead"}))

	@staticmethod
	def _vertrag():
		return {
			"tc_paket": "basic",
			"tc_laufzeit": "Jahr",
			"tc_rechnungsempfaenger": "Zentral",
			"tc_unterzeichner_name": "Erika Beispiel",
			"tc_unterzeichner_funktion": "Geschäftsführerin",
			"tc_unterzeichner_email": "erika@traeger-sued.invalid",
			"tc_vertretung_geprueft": 1,
			"tc_startdatum": add_days(nowdate(), 14),
			"tc_zahlungsweg": "Überweisung",
			"tc_kurzname": "sued",
		}
