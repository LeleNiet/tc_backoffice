import os
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from tc_backoffice import produkt, wechsel
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, ausfuehren, kunde, sim
from tc_backoffice.einrichtung.test_rechte import person


def mandant(name: str, kurz: str, paket: str) -> tuple[str, str]:
	k = kunde(name)
	ausfuehren(produkt.mandant_anlegen(k, kurz, paket, "manuell", "Eva Test", f"eva@{kurz}.invalid"))
	return k, produkt.kundennummer(k)


def status(nummer: str):
	return frappe.get_doc("TC Mandantenstatus", nummer)


def zahlung(k: str):
	return frappe._dict(payment_type="Receive", party_type="Customer", party=k, name="ZAHLUNG-TEST")


class TestWechsel(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()

	def setUp(self):
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		doc = frappe.get_single("TC Einstellungen")
		doc.produkt_aktiv = 1
		doc.produkt_url = SIM + "/api/betreiber/v1"
		doc.save()
		sim("/sim/zuruecksetzen", {"anzahl": 0})

	def tearDown(self):
		frappe.set_user("Administrator")
		self.umgebung.stop()
		sim("/sim/zuruecksetzen")
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def test_upgrade_gilt_sofort(self):
		k, nummer = mandant("Testträger Upgrade", "upgrade", "basic")
		auftrag = ausfuehren(wechsel.wunsch_weitergeben(k, "Premium"))
		self.assertEqual(auftrag.status, "Erledigt")
		antwort = frappe.parse_json(auftrag.antwort)
		self.assertEqual((antwort["art"], antwort["ab"], antwort["vorgemerkt"]), ("upgrade", nowdate(), False))
		self.assertEqual(status(nummer).paket, "premium")

	def test_downgrade_mit_frist_zur_monatsmitte_oder_zum_monatsende(self):
		# Tabelle aus dem Plan; jeder Fall mit eigenem Träger, weil ein vergangener Stichtag sofort wirkt
		for i, (eingang, ab) in enumerate((("2026-03-10", "2026-04-16"), ("2026-03-15", "2026-04-16"), ("2026-03-20", "2026-05-01"))):
			k, _nummer = mandant(f"Testträger Downgrade {i}", f"downgrade-{i}", "ultra")
			antwort = frappe.parse_json(ausfuehren(wechsel.wunsch_weitergeben(k, "Basic", eingang)).antwort)
			self.assertEqual((antwort["art"], antwort["ab"], antwort["vorgemerkt"]), ("downgrade", ab, False), eingang)
		# Wunsch von heute: das kleinere Paket ist vorgemerkt, das höhere gilt weiter
		k, nummer = mandant("Testträger Downgrade heute", "downgrade-heute", "ultra")
		antwort = frappe.parse_json(ausfuehren(wechsel.wunsch_weitergeben(k, "Basic")).antwort)
		s = status(nummer)
		self.assertEqual((s.paket, s.naechstes_paket, str(s.naechstes_ab)), ("ultra", "basic", antwort["ab"]))
		self.assertIn(antwort["ab"][8:], ("01", "16"))

	def test_downgrade_im_jahresvertrag_bis_laufzeitende_gesperrt(self):
		k, nummer = mandant("Testträger Jahresvertrag", "jahr", "basic")
		ende = add_days(nowdate(), 200)
		auftrag = produkt.auftrag_anlegen("laufzeit", nummer, {"kundennummer": nummer, "daten": {"laufzeit_ende": ende}}, kunde=k)
		self.assertEqual(ausfuehren(auftrag).status, "Erledigt")
		self.assertEqual(str(status(nummer).laufzeit_ende), ende)
		# Upgrade in der Laufzeit geht, ein späteres Downgrade bleibt bis zum Laufzeitende gesperrt
		ausfuehren(wechsel.wunsch_weitergeben(k, "Ultra"))
		antwort = frappe.parse_json(ausfuehren(wechsel.wunsch_weitergeben(k, "Basic")).antwort)
		self.assertTrue(antwort["vorgemerkt"])
		self.assertEqual(antwort["ab"], add_days(ende, 1))
		s = status(nummer)
		self.assertEqual((s.paket, s.naechstes_paket, str(s.naechstes_ab)), ("ultra", "basic", add_days(ende, 1)))

	def test_kein_wunsch_aus_der_zukunft(self):
		k, _nummer = mandant("Testträger Zukunft", "zukunft", "basic")
		with self.assertRaises(frappe.ValidationError):
			wechsel.wunsch_weitergeben(k, "Premium", add_days(nowdate(), 1))

	def test_wechsel_des_grundes_vertragsende_hat_vorrang(self):
		k, nummer = mandant("Testträger Grund", "grund", "premium")
		ausfuehren(wechsel.einschraenken(k, "zahlungsverzug", "2. Mahnung ohne Zahlung"))
		self.assertEqual((status(nummer).zustand, status(nummer).grund), ("nur_lesen", "zahlungsverzug"))
		ausfuehren(wechsel.einschraenken(k, "vertragsende"))
		self.assertEqual((status(nummer).zustand, status(nummer).grund), ("nur_lesen", "vertragsende"))
		# Zahlungsverzug hebt nicht auf: hier verweigert, und das Produkt lehnt es ebenso ab
		with self.assertRaises(frappe.ValidationError):
			wechsel.aufheben(k, "zahlungsverzug")
		direkt = produkt.auftrag_anlegen(
			"einschraenkung", nummer, {"kundennummer": nummer, "daten": {"zustand": "aktiv", "grund": "zahlungsverzug"}}, kunde=k
		)
		self.assertEqual(ausfuehren(direkt).status, "Fehler")
		self.assertEqual(status(nummer).zustand, "nur_lesen")
		ausfuehren(wechsel.aufheben(k, "vertragsende", "Vertrag verlängert"))
		self.assertEqual((status(nummer).zustand, status(nummer).grund), ("aktiv", None))
		verlauf = frappe.get_all("TC Einschraenkung", filters={"kunde": k}, fields=["aktion", "grund"], order_by="creation asc")
		self.assertEqual(
			[(v.aktion, v.grund) for v in verlauf],
			[("Einschränken", "zahlungsverzug"), ("Einschränken", "vertragsende"), ("Aufheben", "vertragsende")],
		)

	def test_zahlung_hebt_nur_zahlungsverzug_auf(self):
		k, nummer = mandant("Testträger Zahlung", "zahlung", "basic")
		ausfuehren(wechsel.einschraenken(k, "zahlungsverzug"))
		wechsel.zahlung_gebucht(zahlung(k))
		offen = frappe.get_all("TC Produktauftrag", filters={"kundennummer": nummer, "status": "Offen"}, pluck="name")
		self.assertEqual(len(offen), 1)
		ausfuehren(offen[0])
		self.assertEqual(status(nummer).zustand, "aktiv")
		# Nach Vertragsende ändert eine Zahlung nichts
		ausfuehren(wechsel.einschraenken(k, "vertragsende"))
		wechsel.zahlung_gebucht(zahlung(k))
		self.assertFalse(frappe.db.exists("TC Produktauftrag", {"kundennummer": nummer, "status": "Offen"}))
		self.assertEqual(status(nummer).grund, "vertragsende")

	def test_zahlung_hebt_nicht_auf_solange_etwas_ueberfaellig_ist(self):
		k, nummer = mandant("Testträger Überfällig", "ueberfaellig", "basic")
		ausfuehren(wechsel.einschraenken(k, "zahlungsverzug"))
		with patch.object(wechsel, "ueberfaellig", return_value=True):
			wechsel.zahlung_gebucht(zahlung(k))
		self.assertFalse(frappe.db.exists("TC Produktauftrag", {"kundennummer": nummer, "status": "Offen"}))

	def test_einschraenken_nur_mit_freigabe_eines_gruenders(self):
		k, nummer = mandant("Testträger Freigabe", "freigabe", "basic")
		support = person("support", "TC Onboarding und Support")
		buchhaltung = person("buha", "TC Buchhaltung")
		gruender = person("gf", "TC Geschäftsführung")
		for wer in (support, buchhaltung):
			frappe.set_user(wer)
			with self.assertRaises(frappe.PermissionError):
				wechsel.einschraenkung_setzen(k, "zahlungsverzug")
			with self.assertRaises(frappe.PermissionError):
				wechsel.einschraenkung_aufheben(k, "zahlungsverzug")
		frappe.set_user(gruender)
		auftrag = wechsel.einschraenkung_setzen(k, "zahlungsverzug", "Anruf erfolgt")
		frappe.set_user("Administrator")
		ausfuehren(auftrag)
		self.assertEqual(status(nummer).zustand, "nur_lesen")
		self.assertEqual(frappe.db.get_value("TC Einschraenkung", {"kunde": k}, "ausgeloest_von"), gruender)

	def test_paketwunsch_nur_support_und_geschaeftsfuehrung(self):
		frappe.set_user(person("ae", "TC Vertrieb (AE)"))
		with self.assertRaises(frappe.PermissionError):
			wechsel.paket_wuenschen("ABO-GIBT-ES-NICHT", "Premium")

	def test_verlauf_nur_anhaengen(self):
		k, _nummer = mandant("Testträger Verlauf", "verlauf", "basic")
		wechsel.einschraenken(k, "zahlungsverzug")
		eintrag = frappe.get_doc("TC Einschraenkung", {"kunde": k})
		eintrag.anlass = "geändert"
		with self.assertRaises(frappe.ValidationError):
			eintrag.save(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			eintrag.delete(ignore_permissions=True)
		for rolle in ("TC Geschäftsführung", "TC Buchhaltung", "TC Onboarding Support", "TC Technik"):
			rechte = [p for p in frappe.get_meta("TC Einschraenkung").permissions if p.role == rolle]
			self.assertTrue(rechte and not any(p.write or p.create or p.delete for p in rechte), rolle)

