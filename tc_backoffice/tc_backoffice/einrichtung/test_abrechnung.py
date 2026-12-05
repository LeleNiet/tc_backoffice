"""BO-11: Nutzungsmeldung und Verbrauchszeilen, Cent-genau. Testdaten ohne echte Personen."""

import datetime as dt
import os
from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import abo, abrechnung, produkt
from tc_backoffice.abrechnung import einzelpreis, rechnungsdatum, werktag, zeilenbetrag
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, kunde, sim


GEAENDERT = ("produkt_aktiv", "produkt_url", "bundesland_sitz", "jahresvertrag_nachlass")


def d(wert) -> Decimal:
	return Decimal(str(wert))


class TestRechnen(IntegrationTestCase):
	def test_zeilenbetrag_kaufmaennisch_je_zeile(self):
		self.assertEqual(zeilenbetrag("12.25", "0.30"), d("3.68"))  # 3,675 → 3,68
		self.assertEqual(zeilenbetrag("0.05", "0.30"), d("0.02"))  # 0,015 → 0,02
		self.assertEqual(zeilenbetrag("-0.05", "0.30"), d("-0.02"))  # Storno spiegelbildlich
		self.assertEqual(zeilenbetrag("7.33", "0.20"), d("1.47"))
		self.assertEqual(zeilenbetrag("0.00", "0.40"), d("0.00"))

	def test_einzelpreis_mit_nachlass(self):
		self.assertEqual(einzelpreis("0.30", 20), d("0.24"))
		self.assertEqual(einzelpreis("0.20", 20), d("0.16"))
		self.assertEqual(einzelpreis("0.40", 20), d("0.32"))
		self.assertEqual(einzelpreis("0.30", 15), d("0.26"))  # 0,255 → 0,26
		self.assertEqual(einzelpreis("0.30", 0), d("0.30"))

	def test_ue_nur_mit_zwei_nachkommastellen(self):
		self.assertEqual(abrechnung.ue("12.25"), d("12.25"))
		self.assertEqual(abrechnung.ue("-0.50"), d("-0.50"))
		for falsch in ("1.5", "1", "1.234", "abc", ""):
			with self.assertRaises(frappe.ValidationError):
				abrechnung.ue(falsch)


class TestKalender(IntegrationTestCase):
	def setUp(self):
		self.vorher = frappe.db.get_single_value("TC Einstellungen", "bundesland_sitz")

	def tearDown(self):
		frappe.db.set_single_value("TC Einstellungen", "bundesland_sitz", self.vorher)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def _land(self, land):
		doc = frappe.get_single("TC Einstellungen")
		doc.bundesland_sitz = land
		doc.save()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def test_zweiter_werktag_nach_feiertagen_am_sitz(self):
		self._land("Nordrhein-Westfalen")
		# Neujahr ist Freitag, 4.1. erster, 5.1. zweiter Werktag
		self.assertEqual(rechnungsdatum("2026-12"), dt.date(2027, 1, 5))
		# Allerheiligen (Montag) ist in NRW frei
		self.assertEqual(werktag(2027, 11), dt.date(2027, 11, 3))
		self.assertEqual(rechnungsdatum("2027-03"), dt.date(2027, 4, 2))
		self._land("Berlin")
		self.assertEqual(werktag(2027, 11), dt.date(2027, 11, 2))
		# Wochenende: 1.5.2027 ist Samstag
		self.assertEqual(werktag(2027, 5), dt.date(2027, 5, 4))


class TestVerbrauchszeilen(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()

	def setUp(self):
		# Spätere Testklassen committen (einrichten()); Einstellungen nach jedem Test zurücksetzen
		self.vorher = {f: frappe.db.get_single_value("TC Einstellungen", f) for f in GEAENDERT}
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		doc = frappe.get_single("TC Einstellungen")
		doc.produkt_aktiv = 1
		doc.produkt_url = SIM + "/api/betreiber/v1"
		doc.bundesland_sitz = "Nordrhein-Westfalen"
		doc.jahresvertrag_nachlass = 20
		doc.save()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		sim("/sim/zuruecksetzen", {"anzahl": 0})

	def tearDown(self):
		self.umgebung.stop()
		for feld, wert in self.vorher.items():
			frappe.db.set_single_value("TC Einstellungen", feld, wert)
		sim("/sim/zuruecksetzen")
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def _traeger(self, kurz, laufzeit="Monat", beginn="2027-03-01"):
		k = kunde(f"Testträger Abrechnung {kurz} {frappe.generate_hash(length=5)}")
		name = abo.abo_anlegen(k, "Premium", laufzeit, beginn)
		ausfuehren(produkt.mandant_anlegen(k, f"abr-{kurz}", "premium", "manuell", "Eva Test", f"eva@abr-{kurz}.invalid"))
		return k, name, produkt.kundennummer(k)

	def _nutzung(self, nummer, monat, zeilen, nachtraege=()):
		sim(
			"/sim/nutzung",
			{
				"kundennummer": nummer,
				"monat": monat,
				"zeilen": [{"standort_id": s, "standort_name": f"Standort {s}", "paket": p, "ue": u} for s, p, u in zeilen],
				"nachtraege": [
					{"standort_id": s, "standort_name": f"Standort {s}", "paket": p, "ue": u, "leistungsmonat": m} for s, p, u, m in nachtraege
				],
			},
		)

	def _entwurf(self, name, monatsende):
		frappe.get_doc("Subscription", name).process(posting_date=monatsende)
		von = monatsende[:8] + "01"
		return frappe.db.get_value("Sales Invoice", {"subscription": name, "from_date": von, "docstatus": 0}, "name")

	def _ue_zeilen(self, rechnung):
		return [z for z in frappe.get_doc("Sales Invoice", rechnung).items if z.item_code in abrechnung.PAKET_ARTIKEL.values()]

	def _preis(self, paket):
		return abrechnung.listenpreis(abrechnung.PAKET_ARTIKEL[paket], "Standard Selling")

	def test_zeilen_je_standort_und_paket_cent_genau(self):
		k, name, nummer = self._traeger("monat")
		zeilen = [("st1", "premium", "12.25"), ("st2", "premium", "0.05"), ("st1", "basic", "7.33"), ("st3", "ultra", "0.00")]
		self._nutzung(nummer, "2027-03", zeilen)
		rechnung = self._entwurf(name, "2027-03-31")
		self.assertTrue(abrechnung.zeilen_anhaengen(rechnung))
		ue_zeilen = self._ue_zeilen(rechnung)
		self.assertEqual(len(ue_zeilen), 3)  # Zeilen über 0 UE entfallen
		erwartet = sum(zeilenbetrag(u, self._preis(p)) for _s, p, u in zeilen)
		self.assertEqual(sum(d(z.amount) for z in ue_zeilen), erwartet)
		self.assertEqual(abrechnung.erwartete_summe(rechnung), erwartet)
		for z, (s, p, u) in zip(ue_zeilen, zeilen):
			self.assertEqual((z.tc_standort_id, d(z.qty).quantize(d("0.01")), d(z.amount)), (s, d(u), zeilenbetrag(u, self._preis(p))))
			self.assertEqual(z.tc_leistungsmonat, "2027-03")
		doc = frappe.get_doc("Sales Invoice", rechnung)
		self.assertEqual(str(doc.posting_date), "2027-04-02")
		self.assertEqual(str(doc.due_date), "2027-04-16")
		meldung = frappe.get_doc("TC Nutzungsmeldung", doc.tc_nutzungsmeldung)
		self.assertEqual((meldung.status, meldung.rechnung, meldung.monat), ("Angehängt", rechnung, "2027-03"))
		self.assertEqual(d(meldung.summe_ue), d("19.63"))
		# Wiederholung ändert nichts
		self.assertFalse(abrechnung.zeilen_anhaengen(rechnung))
		self.assertEqual(len(self._ue_zeilen(rechnung)), 3)

	def test_nachlass_im_jahresvertrag_als_zeilenrabatt(self):
		# Beginn 15.2.: Laufzeit ab 1.3., Februar ohne Nachlass
		k, name, nummer = self._traeger("jahr", "Jahr", "2027-02-15")
		self._nutzung(nummer, "2027-03", [("st1", "premium", "12.25")], [("st1", "premium", "1.10", "2027-02")])
		self._entwurf(name, "2027-02-28")
		rechnung = self._entwurf(name, "2027-03-31")
		abrechnung.zeilen_anhaengen(rechnung)
		monat, nachtrag = self._ue_zeilen(rechnung)
		preis = self._preis("premium")
		self.assertEqual(d(monat.discount_percentage), d(20))
		self.assertEqual(d(monat.rate), einzelpreis(preis, 20))
		self.assertEqual(d(monat.amount), zeilenbetrag("12.25", einzelpreis(preis, 20)))
		self.assertEqual(d(nachtrag.discount_percentage), d(0))
		self.assertEqual(d(nachtrag.amount), zeilenbetrag("1.10", preis))
		self.assertIn("Februar 2027", nachtrag.description)
		# Die Grundgebühr bleibt ohne Nachlass
		for z in frappe.get_doc("Sales Invoice", rechnung).items:
			if z.item_code == abo.GRUNDGEBUEHR_ARTIKEL:
				self.assertFalse(z.discount_percentage)

	def test_nachtrag_und_storno_mit_ursprungsrechnung(self):
		k, name, nummer = self._traeger("storno", beginn="2027-02-01")
		self._nutzung(nummer, "2027-02", [("st1", "premium", "10.00")])
		februar = self._entwurf(name, "2027-02-28")
		abrechnung.zeilen_anhaengen(februar)
		gebucht = frappe.get_doc("Sales Invoice", februar)
		gebucht.submit()
		februar = gebucht.name  # beim Buchen bekommt der Entwurf seine RE-Nummer
		self._nutzung(nummer, "2027-03", [("st1", "premium", "4.00")], [("st1", "premium", "-0.50", "2027-02"), ("st1", "premium", "0.25", "2027-02")])
		maerz = self._entwurf(name, "2027-03-31")
		abrechnung.zeilen_anhaengen(maerz)
		zeilen = self._ue_zeilen(maerz)
		self.assertEqual([z.tc_leistungsmonat for z in zeilen], ["2027-03", "2027-02", "2027-02"])
		self.assertEqual([z.tc_ursprungsrechnung for z in zeilen], [None, februar, februar])
		self.assertTrue(zeilen[1].description.startswith("Storno UE Premium aus Februar 2027"))
		self.assertTrue(zeilen[2].description.startswith("Nachtrag UE Premium aus Februar 2027"))
		preis = self._preis("premium")
		self.assertEqual(d(zeilen[1].amount), zeilenbetrag("-0.50", preis))
		erwartet = zeilenbetrag("4.00", preis) + zeilenbetrag("-0.50", preis) + zeilenbetrag("0.25", preis)
		self.assertEqual(sum(d(z.amount) for z in zeilen), erwartet)
		arten = frappe.get_all("TC Nutzungszeile", filters={"parent": f"{nummer}-2027-03"}, pluck="art", order_by="idx")
		self.assertEqual(arten, ["Monat", "Storno", "Nachtrag"])

	def test_zweite_meldung_fuer_denselben_monat_abgewiesen(self):
		k, name, nummer = self._traeger("doppelt")
		self._nutzung(nummer, "2027-03", [("st1", "premium", "1.00")])
		erste = abrechnung.meldung_holen(k, "2027-03")
		self.assertEqual(abrechnung.meldung_holen(k, "2027-03"), erste)
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc(
				{
					"doctype": "TC Nutzungsmeldung",
					"kunde": k,
					"kundennummer": nummer,
					"monat": "2027-03",
					"zeilen": [{"art": "Monat", "leistungsmonat": "2027-03", "standort_id": "st1", "paket": "basic", "ue": 5}],
				}
			).insert(ignore_permissions=True)
		meldung = frappe.get_doc("TC Nutzungsmeldung", erste)
		meldung.summe_ue = 99
		with self.assertRaises(frappe.ValidationError):
			meldung.save(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			meldung.delete(ignore_permissions=True)

	def test_standort_mit_eigener_rechnung(self):
		k, name, nummer = self._traeger("neben")
		tochter = kunde(f"Testträger Tochter {frappe.generate_hash(length=5)}")
		neben = frappe.get_doc(
			{
				"doctype": "Subscription",
				"party_type": "Customer",
				"party": tochter,
				"company": frappe.db.get_value("Subscription", name, "company"),
				"tc_abo_art": abo.NEBEN,
				"tc_haupt_abo": name,
				"tc_vertragsbeginn": "2027-03-01",
				"tc_standort_ids": "st2",
				"plans": [{"plan": abo.PLAN_PLATZHALTER, "qty": 1}],
			}
		).insert(ignore_permissions=True)
		self._nutzung(nummer, "2027-03", [("st1", "premium", "3.00"), ("st2", "premium", "2.00")])
		haupt_rechnung = self._entwurf(name, "2027-03-31")
		neben_rechnung = self._entwurf(neben.name, "2027-03-31")
		abrechnung.zeilen_anhaengen(haupt_rechnung)
		abrechnung.zeilen_anhaengen(neben_rechnung)
		self.assertEqual([z.tc_standort_id for z in self._ue_zeilen(haupt_rechnung)], ["st1"])
		self.assertEqual([z.tc_standort_id for z in self._ue_zeilen(neben_rechnung)], ["st2"])
		# Die Platzhalterzeile über 0 € ist weg (BO-07), sobald Verbrauchszeilen dranhängen
		artikel = [z.item_code for z in frappe.get_doc("Sales Invoice", neben_rechnung).items]
		self.assertNotIn(abo.PLATZHALTER_ARTIKEL, artikel)
		self.assertEqual(frappe.db.count("TC Nutzungsmeldung", {"kundennummer": nummer}), 1)

	def test_monatslauf_wartet_auf_den_zweiten_werktag(self):
		k, name, nummer = self._traeger("lauf")
		self._nutzung(nummer, "2027-03", [("st1", "premium", "2.00")])
		rechnung = self._entwurf(name, "2027-03-31")
		self.assertEqual(abrechnung.monatslauf("2027-04-01"), {"warten": "2027-04-02"})
		self.assertFalse(frappe.db.get_value("Sales Invoice", rechnung, "tc_nutzungsmeldung"))
		ergebnis = abrechnung.monatslauf("2027-04-02")
		self.assertGreaterEqual(ergebnis["ergaenzt"], 1)
		self.assertTrue(frappe.db.get_value("Sales Invoice", rechnung, "tc_nutzungsmeldung"))
