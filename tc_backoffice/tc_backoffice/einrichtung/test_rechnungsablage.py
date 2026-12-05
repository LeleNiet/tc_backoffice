"""BO-24: Gebuchte Rechnungen erscheinen beim Träger im Produkt. Testdaten ohne echte Personen."""

import base64
import hashlib
import os
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase

from tc_backoffice import abo, abrechnung, produkt, rechnungsablage, rechnungslauf
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, sim
from tc_backoffice.einrichtung.test_rechnungslauf import firma_fuer_e_rechnung
from tc_backoffice.rechnung.test_rechnung import _kunde

GEAENDERT = ("produkt_aktiv", "produkt_url", "bundesland_sitz", "versand_aktiv", "rechnung_kontakt")


def im_produkt(nummer: str) -> list[dict]:
	antwort = requests.get(
		f"{SIM}/api/betreiber/v1/mandanten/{nummer}/rechnungen", headers={"Authorization": "Bearer sim-schluessel"}, timeout=10
	)
	antwort.raise_for_status()
	return antwort.json()


class TestRechnungsablage(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.kontakt = firma_fuer_e_rechnung()
		frappe.db.commit()
		frappe.local.conf.host_name = "http://frontend:8080"

	def setUp(self):
		self.vorher = {f: frappe.db.get_single_value("TC Einstellungen", f) for f in GEAENDERT}
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		doc = frappe.get_single("TC Einstellungen")
		doc.update(
			{
				"produkt_aktiv": 1,
				"produkt_url": SIM + "/api/betreiber/v1",
				"bundesland_sitz": "Nordrhein-Westfalen",
				"versand_aktiv": 1,
				"rechnung_kontakt": self.kontakt,
			}
		)
		doc.save()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		sim("/sim/zuruecksetzen", {"anzahl": 0})

	def tearDown(self):
		self.umgebung.stop()
		for feld, wert in self.vorher.items():
			frappe.db.set_single_value("TC Einstellungen", feld, wert)
		sim("/sim/zuruecksetzen")
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def _traeger(self, kurz, beginn="2027-03-01"):
		k = _kunde(f"Testträger Ablage {kurz} {frappe.generate_hash(length=5)}").name
		name = abo.abo_anlegen(k, "Premium", "Monat", beginn)
		ausfuehren(produkt.mandant_anlegen(k, f"ablage-{kurz}", "premium", "manuell", "Eva Test", f"eva@ablage-{kurz}.invalid"))
		return k, name, produkt.kundennummer(k)

	def _gebucht(self, abo_name, nummer, monat, zeilen, nachtraege=()):
		sim(
			"/sim/nutzung",
			{
				"kundennummer": nummer,
				"monat": monat,
				"zeilen": [{"standort_id": s, "standort_name": s, "paket": "premium", "ue": u} for s, u in zeilen],
				"nachtraege": [{"standort_id": "st1", "standort_name": "st1", "paket": "premium", "ue": u, "leistungsmonat": m} for u, m in nachtraege],
			},
		)
		frappe.get_doc("Subscription", abo_name).process(posting_date=frappe.utils.get_last_day(abrechnung.monatsanfang(monat)))
		rechnung = frappe.db.get_value(
			"Sales Invoice", {"subscription": abo_name, "from_date": abrechnung.monatsanfang(monat), "docstatus": 0, "is_return": 0}, "name"
		)
		abrechnung.zeilen_anhaengen(rechnung)
		self.assertEqual(rechnungslauf.fortsetzen(f"{abo_name}-{monat}"), rechnungslauf.VERSENDET)
		# beim Buchen bekommt der Entwurf seine RE-Nummer; der Lauf verweist auf sie
		return frappe.db.get_value("TC Rechnungslauf", f"{abo_name}-{monat}", "rechnung")

	def _auftrag(self, rechnung):
		return frappe.db.get_value(
			"TC Produktauftrag", {"art": rechnungsablage.ART, "nutzlast": ["like", f'%"rechnung": "{rechnung}"%']}, "name"
		)

	def test_rechnung_erscheint_beim_traeger_im_produkt(self):
		k, a, nummer = self._traeger("monat")
		rechnung = self._gebucht(a, nummer, "2027-03", [("st1", "12.25")])
		self.assertEqual(ausfuehren(self._auftrag(rechnung)).status, "Erledigt")
		liste = im_produkt(nummer)
		self.assertEqual([r["nummer"] for r in liste], [rechnung])
		doc = frappe.get_doc("Sales Invoice", rechnung)
		archiv = rechnungsablage.pdf(doc)
		self.assertEqual(liste[0]["sha256"], hashlib.sha256(archiv).hexdigest(), "dasselbe PDF wie in der Mail")
		self.assertEqual(
			(liste[0]["art"], liste[0]["betrag"], liste[0]["datum"], liste[0]["leistungsmonat"]),
			("rechnung", f"{abrechnung.cent(doc.grand_total):.2f}", "2027-04-02", "2027-03"),
		)
		self.assertTrue(frappe.db.get_value("Sales Invoice", rechnung, "tc_im_produkt_am"))
		# Nachholen findet nichts mehr, ein zweiter Aufruf legt nichts doppelt ab
		self.assertEqual(rechnungsablage.nachholen(), 0)
		auftrag = produkt.auftrag_anlegen(rechnungsablage.ART, nummer, {"kundennummer": nummer, "rechnung": rechnung, "wiederholt": 1}, kunde=k)
		self.assertEqual(ausfuehren(auftrag).status, "Erledigt")
		self.assertEqual(len(im_produkt(nummer)), 1)

	def test_gutschrift_mit_negativem_betrag(self):
		k, a, nummer = self._traeger("gutschrift", beginn="2027-02-01")
		februar = self._gebucht(a, nummer, "2027-02", [("st1", "10.00")])
		ausfuehren(self._auftrag(februar))
		self._gebucht(a, nummer, "2027-03", [("st1", "0.50")], [("-5.00", "2027-02")])
		gutschrift = frappe.db.get_value("Sales Invoice", {"return_against": februar, "docstatus": 1}, "name")
		ausfuehren(self._auftrag(gutschrift))
		eintrag = next(r for r in im_produkt(nummer) if r["nummer"] == gutschrift)
		self.assertEqual(eintrag["art"], "rechnungskorrektur")
		self.assertTrue(eintrag["betrag"].startswith("-"))

	def test_kunde_ohne_mandant_und_geaenderte_fassung(self):
		ohne = _kunde(f"Testkunde ohne Mandant {frappe.generate_hash(length=5)}")
		self.assertIsNone(rechnungsablage.mandant_der_rechnung(frappe._dict(customer=ohne.name, subscription=None)))
		k, a, nummer = self._traeger("fassung")
		rechnung = self._gebucht(a, nummer, "2027-03", [("st1", "1.00")])
		ausfuehren(self._auftrag(rechnung))
		# Eine andere Fassung derselben Nummer lehnt das Produkt ab: der Auftrag endet als Fehler mit Alarm
		anders = b"%PDF-1.4 andere Fassung"
		with patch.object(rechnungsablage, "pdf", return_value=anders):
			auftrag = produkt.auftrag_anlegen(rechnungsablage.ART, nummer, {"kundennummer": nummer, "rechnung": rechnung, "neu": 1}, kunde=k)
			self.assertEqual(ausfuehren(auftrag).status, "Fehler")
		self.assertEqual(im_produkt(nummer)[0]["sha256"], hashlib.sha256(rechnungsablage.pdf(frappe.get_doc("Sales Invoice", rechnung))).hexdigest())
		self.assertTrue(base64.b64encode(anders))
