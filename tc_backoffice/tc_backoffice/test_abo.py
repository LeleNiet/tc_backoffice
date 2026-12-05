"""BO-07: Abo-Modul. Testdaten ohne echte Personen; Termine in der Zukunft, damit ERPNext beim
Anlegen nichts nachberechnet und jeder Lauf mit festem Buchungstag gerufen wird."""

from decimal import Decimal

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate

from tc_backoffice import abo
from tc_backoffice.einrichtung import abo as abo_einrichtung
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.grunddaten import firma

TESTPLAN = "TC Test Grundgebühr 99"
GRUNDGEBUEHR = Decimal("99.00")


class TestAnteiligeGrundgebuehr(IntegrationTestCase):
	"""Rechnen ohne Datenbank, Cent-genau."""

	def test_voller_monat(self):
		self.assertEqual(abo.anteilige_grundgebuehr(GRUNDGEBUEHR, "2027-03-01", "2027-03-31"), Decimal("99.00"))

	def test_kuendigung_zum_15(self):
		# 15 von 31 Tagen: 99 × 15 / 31 = 47,9032… → 47,90
		self.assertEqual(abo.anteilige_grundgebuehr(GRUNDGEBUEHR, "2027-03-01", "2027-03-15", ende="2027-03-15"), Decimal("47.90"))
		# Februar: 99 × 15 / 28 = 53,0357… → 53,04
		self.assertEqual(abo.anteilige_grundgebuehr(GRUNDGEBUEHR, "2027-02-01", "2027-02-15", ende="2027-02-15"), Decimal("53.04"))
		# April: 99 × 15 / 30 = 49,50
		self.assertEqual(abo.anteilige_grundgebuehr(GRUNDGEBUEHR, "2027-04-01", "2027-04-15", ende="2027-04-15"), Decimal("49.50"))

	def test_beginn_im_monat(self):
		# Beginn 20.3.: 12 von 31 Tagen, 99 × 12 / 31 = 38,3225… → 38,32
		self.assertEqual(abo.anteilige_grundgebuehr(GRUNDGEBUEHR, "2027-03-01", "2027-03-31", beginn="2027-03-20"), Decimal("38.32"))

	def test_beginn_und_ende_im_selben_monat(self):
		# 10.4. bis 15.4.: 6 von 30 Tagen = 19,80
		self.assertEqual(
			abo.anteilige_grundgebuehr(GRUNDGEBUEHR, "2027-04-01", "2027-04-15", beginn="2027-04-10", ende="2027-04-15"), Decimal("19.80")
		)

	def test_kaufmaennisch_gerundet(self):
		# 0,01 × 15 / 30 = 0,005 → 0,01 (nicht abgerundet)
		self.assertEqual(abo.anteilige_grundgebuehr("0.01", "2027-04-01", "2027-04-15", ende="2027-04-15"), Decimal("0.01"))

	def test_zeitraum_ueber_monatsgrenze_abgelehnt(self):
		self.assertRaises(frappe.ValidationError, abo.anteilige_grundgebuehr, GRUNDGEBUEHR, "2027-03-01", "2027-04-01")

	def test_fruehestes_ende_nach_plan(self):
		self.assertEqual(abo.fruehestes_ende("2027-03-10"), getdate("2027-04-15"))
		self.assertEqual(abo.fruehestes_ende("2027-03-15"), getdate("2027-04-15"))
		self.assertEqual(abo.fruehestes_ende("2027-03-20"), getdate("2027-04-30"))
		self.assertEqual(abo.fruehestes_ende("2027-01-31"), getdate("2027-02-28"))

	def test_laufzeitende(self):
		self.assertEqual(abo.laufzeitende("2027-03-01", 12), getdate("2028-02-29"))


class TestAbo(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()

	def setUp(self):
		frappe.set_user("Administrator")
		self._lauf = frappe.generate_hash(length=6)
		einstellungen = frappe.get_single("TC Einstellungen")
		if einstellungen.jahresvertrag_nachlass != 20 or einstellungen.jahresvertrag_monate != 12:
			einstellungen.jahresvertrag_nachlass, einstellungen.jahresvertrag_monate = 20, 12
			einstellungen.save()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		if not frappe.db.exists("Subscription Plan", TESTPLAN):
			frappe.get_doc(
				{
					"doctype": "Subscription Plan",
					"plan_name": TESTPLAN,
					"item": abo.GRUNDGEBUEHR_ARTIKEL,
					"price_determination": "Fixed Rate",
					"cost": 99,
					"currency": "EUR",
					"billing_interval": "Month",
					"billing_interval_count": 1,
				}
			).insert()
		self.kunde = self._kunde(f"Testträger {self._testMethodName}")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.flags.tc_kuendigung = False
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def _kunde(self, name):
		# eindeutig je Lauf: die Einrichtung schreibt fest, Testdaten bleiben sonst liegen
		name = f"{name} {self._lauf}"
		# Kunden heißen KD-<Debitorennummer>: über den Kundennamen suchen, die Nummer zurückgeben
		vorhanden = frappe.db.get_value("Customer", {"customer_name": name})
		if vorhanden:
			return vorhanden
		return frappe.get_doc({"doctype": "Customer", "customer_name": name, "customer_type": "Company"}).insert().name

	def _abo(self, beginn="2027-03-01", kunde=None, **werte):
		doc = frappe.get_doc(
			{
				"doctype": "Subscription",
				"party_type": "Customer",
				"party": kunde or self.kunde,
				"company": firma(),
				"tc_vertragsbeginn": beginn,
				"tc_paket": "Basic",
				**werte,
			}
		)
		if "plans" not in werte:
			plan = TESTPLAN if werte.get("tc_abo_art", abo.HAUPT) == abo.HAUPT else abo.PLAN_PLATZHALTER
			doc.append("plans", {"plan": plan, "qty": 1})
		return doc.insert()

	def _rechnungen(self, name):
		return frappe.get_all(
			"Sales Invoice", filters={"subscription": name}, fields=["name", "from_date", "to_date", "docstatus", "posting_date"], order_by="from_date"
		)

	def _grundgebuehr(self, rechnung):
		zeilen = [z for z in frappe.get_doc("Sales Invoice", rechnung).items if z.item_code == abo.GRUNDGEBUEHR_ARTIKEL]
		self.assertEqual(len(zeilen), 1)
		return Decimal(str(zeilen[0].amount)).quantize(Decimal("0.01"))

	# ------------------------------------------------ die sechs festen Einstellungen

	def test_1_neue_rechnung_trotz_offener_rechnung(self):
		doc = self._abo(generate_new_invoices_past_due_date=0)
		self.assertEqual(doc.generate_new_invoices_past_due_date, 1)
		doc.generate_new_invoices_past_due_date = 0
		doc.save()
		self.assertEqual(doc.generate_new_invoices_past_due_date, 1)

	def test_2_anteilige_berechnung_aus(self):
		einstellungen = frappe.get_single("Subscription Settings")
		einstellungen.prorate = 1
		einstellungen.cancel_after_grace = 1
		einstellungen.save()
		einstellungen.reload()
		self.assertEqual(einstellungen.prorate, 0)
		# Nach Zahlungsverzug wird nie automatisch gekündigt
		self.assertEqual(einstellungen.cancel_after_grace, 0)
		# Die volle Grundgebühr hängt nicht vom Tag des Laufs ab
		doc = self._abo()
		doc.process(posting_date="2027-04-03")
		self.assertEqual(self._grundgebuehr(self._rechnungen(doc.name)[0].name), Decimal("99.00"))

	def test_3_rechnungen_nicht_automatisch_buchen(self):
		doc = self._abo(submit_invoice=1)
		self.assertEqual(doc.submit_invoice, 0)
		doc.process(posting_date="2027-03-31")
		rechnungen = self._rechnungen(doc.name)
		self.assertEqual(len(rechnungen), 1)
		self.assertEqual(rechnungen[0].docstatus, 0)

	def test_4_rabatt_auf_nettobetrag(self):
		doc = self._abo(apply_additional_discount="Grand Total", additional_discount_percentage=10)
		self.assertEqual(doc.apply_additional_discount, "Net Total")
		doc.process(posting_date="2027-03-31")
		rechnung = frappe.get_doc("Sales Invoice", self._rechnungen(doc.name)[0].name)
		self.assertEqual(rechnung.apply_discount_on, "Net Total")
		self.assertEqual(rechnung.additional_discount_percentage, 10)

	def test_5_beginn_am_monatsersten(self):
		doc = self._abo(beginn="2027-03-20", follow_calendar_months=1)
		self.assertEqual(getdate(doc.start_date), getdate("2027-03-01"))
		self.assertEqual(getdate(doc.tc_vertragsbeginn), getdate("2027-03-20"))
		self.assertEqual(doc.follow_calendar_months, 0)
		self.assertFalse(doc.end_date)
		self.assertEqual(getdate(doc.current_invoice_start), getdate("2027-03-01"))
		self.assertEqual(getdate(doc.current_invoice_end), getdate("2027-03-31"))
		doc.process(posting_date="2027-03-31")
		doc.process(posting_date="2027-04-30")
		zeitraeume = [(str(r.from_date), str(r.to_date)) for r in self._rechnungen(doc.name)]
		self.assertEqual(zeitraeume, [("2027-03-01", "2027-03-31"), ("2027-04-01", "2027-04-30")])
		# Beginn am 20.3.: Grundgebühr im ersten Monat anteilig 12/31, danach voll
		rechnungen = self._rechnungen(doc.name)
		self.assertEqual(self._grundgebuehr(rechnungen[0].name), Decimal("38.32"))
		self.assertEqual(self._grundgebuehr(rechnungen[1].name), Decimal("99.00"))
		# Vertragsbeginn lässt sich nachträglich nicht ändern
		doc.reload()
		doc.tc_vertragsbeginn = "2027-03-25"
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_6_kuendigung_nur_ueber_app(self):
		doc = self._abo()
		# Standard-Knopf: gesperrt
		self.assertRaises(frappe.ValidationError, doc.cancel_subscription)
		doc.reload()
		self.assertNotEqual(doc.status, "Cancelled")
		# Neues Abo mit Enddatum: gesperrt
		self.assertRaises(frappe.ValidationError, self._abo, kunde=self._kunde("Testträger Ende"), end_date="2027-12-31")
		# Kündigungsfelder von Hand: gesperrt
		doc.reload()
		doc.tc_kuendigung_zum = "2027-06-30"
		self.assertRaises(frappe.ValidationError, doc.save)

	# ------------------------------------------------ Kündigung

	def test_kuendigung_zum_15_anteilig(self):
		doc = self._abo()
		doc.process(posting_date="2027-03-31")  # März voll, Zeitraum jetzt April
		abo.kuendigen(doc.name, eingang="2027-03-10", zum="2027-04-15")
		doc.reload()
		self.assertEqual(getdate(doc.end_date), getdate("2027-04-15"))
		self.assertEqual(getdate(doc.current_invoice_end), getdate("2027-04-15"))
		self.assertEqual(getdate(doc.tc_kuendigung_zum), getdate("2027-04-15"))
		doc.process(posting_date="2027-04-15")
		doc.reload()
		rechnungen = self._rechnungen(doc.name)
		self.assertEqual([(str(r.from_date), str(r.to_date)) for r in rechnungen], [("2027-03-01", "2027-03-31"), ("2027-04-01", "2027-04-15")])
		# 99 × 15 / 30 = 49,50
		self.assertEqual(self._grundgebuehr(rechnungen[1].name), Decimal("49.50"))
		# danach keine Rechnung mehr
		doc.process(posting_date="2027-05-31")
		self.assertEqual(len(self._rechnungen(doc.name)), 2)

	def test_kuendigung_zum_15_im_maerz_cent_genau(self):
		doc = self._abo(beginn="2027-02-01")
		doc.process(posting_date="2027-02-28")
		abo.kuendigen(doc.name, eingang="2027-02-10", zum="2027-03-15")
		doc.reload()
		doc.process(posting_date="2027-03-15")
		rechnungen = self._rechnungen(doc.name)
		self.assertEqual(str(rechnungen[-1].to_date), "2027-03-15")
		# 99 × 15 / 31 = 47,9032… → 47,90
		self.assertEqual(self._grundgebuehr(rechnungen[-1].name), Decimal("47.90"))

	def test_kuendigung_im_ersten_monat(self):
		# Vertragsbeginn 1.5., Kündigung geht schon am 1.4. ein und wirkt zum 15.5. (erster Monat).
		# ERPNext lässt dort kein Enddatum zu; die App erzeugt die Schlussrechnung selbst.
		doc = self._abo(beginn="2027-05-01")
		abo.kuendigen(doc.name, eingang="2027-04-01", zum="2027-05-15")
		doc.reload()
		self.assertEqual(doc.status, "Cancelled")
		self.assertFalse(doc.end_date)
		self.assertEqual(getdate(doc.tc_kuendigung_zum), getdate("2027-05-15"))
		rechnungen = self._rechnungen(doc.name)
		self.assertEqual([(str(r.from_date), str(r.to_date), r.docstatus) for r in rechnungen], [("2027-05-01", "2027-05-15", 0)])
		self.assertEqual(str(rechnungen[0].posting_date), "2027-05-15")
		# 99 × 15 / 31 = 47,90
		self.assertEqual(self._grundgebuehr(rechnungen[0].name), Decimal("47.90"))
		# Gekündigte Abos verarbeitet der Monatslauf von ERPNext nicht mehr
		self.assertNotIn(doc.name, frappe.get_list("Subscription", filters={"status": ("!=", "Cancelled")}, pluck="name"))

	def test_kuendigung_frist(self):
		doc = self._abo()
		doc.process(posting_date="2027-03-31")
		# weniger als ein Monat Frist
		self.assertRaises(frappe.ValidationError, abo.kuendigen, doc.name, eingang="2027-04-01", zum="2027-04-30")
		# kein Stichtag
		self.assertRaises(frappe.ValidationError, abo.kuendigen, doc.name, eingang="2027-03-01", zum="2027-04-20")
		# ohne Datum: frühestmöglich
		self.assertEqual(abo.kuendigen(doc.name, eingang="2027-04-01")["zum"], "2027-05-15")
		self.assertRaises(frappe.ValidationError, abo.kuendigen, doc.name, eingang="2027-04-01")

	def test_kuendigung_vor_vertragsbeginn_abgelehnt(self):
		doc = self._abo(beginn="2027-06-01")
		self.assertRaises(frappe.ValidationError, abo.kuendigen, doc.name, eingang="2027-03-10", zum="2027-04-15")

	def test_kuendigung_jahresvertrag_nur_zum_laufzeitende(self):
		doc = self._abo(tc_laufzeit=abo.JAHR)
		self.assertEqual(getdate(doc.tc_laufzeitende), getdate("2028-02-29"))
		self.assertRaises(frappe.ValidationError, abo.kuendigen, doc.name, eingang="2027-03-10", zum="2027-04-15")
		self.assertEqual(abo.kuendigen(doc.name, eingang="2027-03-10")["zum"], "2028-02-29")

	def test_kuendigen_braucht_schreibrecht(self):
		doc = self._abo()
		nutzer = "abo-lesen@beispiel.invalid"
		if not frappe.db.exists("User", nutzer):
			frappe.get_doc({"doctype": "User", "email": nutzer, "first_name": "Lesen", "send_welcome_email": 0}).insert()
		benutzer = frappe.get_doc("User", nutzer)
		benutzer.add_roles("TC Vertrieb")
		frappe.set_user(nutzer)
		self.assertTrue(frappe.has_permission("Subscription", "read", doc.name))
		self.assertRaises(frappe.PermissionError, abo.kuendigen, doc.name, eingang="2027-03-10", zum="2027-04-15")

	# ------------------------------------------------ Felder, Haupt- und Neben-Abo

	def test_jahresvertrag_speichert_satz(self):
		einstellungen = frappe.get_single("TC Einstellungen")
		einstellungen.jahresvertrag_nachlass = 20
		einstellungen.save()
		doc = self._abo(beginn="2027-03-20", tc_laufzeit=abo.JAHR)
		self.assertEqual(getdate(doc.tc_laufzeitbeginn), getdate("2027-04-01"))
		self.assertEqual(getdate(doc.tc_laufzeitende), getdate("2028-03-31"))
		self.assertEqual(doc.tc_nachlass, 20)
		self.assertEqual(abo.nachlass_am(doc.name, "2027-03-25"), 0)
		self.assertEqual(abo.nachlass_am(doc.name, "2027-04-01"), 20)
		self.assertEqual(abo.nachlass_am(doc.name, "2028-04-01"), 0)
		# geänderter Satz gilt nur für neue Verträge
		einstellungen.reload()
		einstellungen.jahresvertrag_nachlass = 25
		einstellungen.save()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
		doc.reload()
		doc.tc_nachlass = 25
		doc.tc_laufzeitende = "2029-01-01"
		doc.save()
		self.assertEqual(doc.tc_nachlass, 20)
		self.assertEqual(getdate(doc.tc_laufzeitende), getdate("2028-03-31"))
		# zurück in den Monatsvertrag nicht während der Laufzeit
		doc.tc_laufzeit = abo.MONAT
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_wechsel_in_den_jahresvertrag(self):
		doc = self._abo()
		doc.tc_laufzeit = abo.JAHR
		doc.save()
		beginn = abo.naechster_monatserster(frappe.utils.add_days(frappe.utils.nowdate(), 1))
		self.assertEqual(getdate(doc.tc_laufzeitbeginn), beginn)
		self.assertEqual(getdate(doc.tc_laufzeitende), abo.laufzeitende(beginn, 12))

	def test_haupt_abo_einmal_je_traeger_mit_grundgebuehr(self):
		self._abo()
		self.assertRaises(frappe.ValidationError, self._abo, beginn="2027-04-01")
		# ohne Grundgebühr kein Haupt-Abo
		self.assertRaises(
			frappe.ValidationError,
			self._abo,
			kunde=self._kunde("Testträger Ohne"),
			plans=[{"plan": abo.PLAN_PLATZHALTER, "qty": 1}],
		)

	def test_neben_abo_uebernimmt_paket_und_laufzeit(self):
		haupt = self._abo(tc_laufzeit=abo.JAHR, tc_paket="Premium")
		standort = self._kunde("Testträger Standort Nord")
		neben = self._abo(kunde=standort, tc_abo_art=abo.NEBEN, tc_haupt_abo=haupt.name, tc_paket="Basic", tc_laufzeit=abo.MONAT)
		self.assertEqual(neben.tc_paket, "Premium")
		self.assertEqual(neben.tc_laufzeit, abo.JAHR)
		self.assertEqual(neben.tc_nachlass, haupt.tc_nachlass)
		self.assertEqual([p.plan for p in neben.plans], [abo.PLAN_PLATZHALTER])
		# Paketwechsel am Haupt-Abo gilt für den ganzen Träger
		haupt.reload()
		haupt.tc_paket = "Ultra"
		haupt.save()
		self.assertEqual(frappe.db.get_value("Subscription", neben.name, "tc_paket"), "Ultra")
		# Neben-Abo mit Grundgebühr abgelehnt
		self.assertRaises(
			frappe.ValidationError,
			self._abo,
			kunde=self._kunde("Testträger Standort Süd"),
			tc_abo_art=abo.NEBEN,
			tc_haupt_abo=haupt.name,
			plans=[{"plan": TESTPLAN, "qty": 1}],
		)
		# Kündigung des Haupt-Abos nimmt das Neben-Abo mit
		abo.kuendigen(haupt.name, eingang="2027-03-10")
		self.assertEqual(str(frappe.db.get_value("Subscription", neben.name, "tc_kuendigung_zum")), "2028-02-29")

	def test_platzhalter_wird_entfernt(self):
		haupt = self._abo()
		neben = self._abo(kunde=self._kunde("Testträger Standort West"), tc_abo_art=abo.NEBEN, tc_haupt_abo=haupt.name)
		neben.process(posting_date="2027-03-31")
		rechnung = frappe.get_doc("Sales Invoice", self._rechnungen(neben.name)[0].name)
		self.assertEqual([z.item_code for z in rechnung.items], [abo.PLATZHALTER_ARTIKEL])
		self.assertEqual(rechnung.net_total, 0)
		# nur Platzhalter: nicht buchbar
		self.assertRaises(frappe.ValidationError, rechnung.submit)
		rechnung.reload()
		rechnung.append("items", {"item_code": "UE-BASIC", "qty": 12.5, "rate": 0.2})
		rechnung.save()
		self.assertEqual([z.item_code for z in rechnung.items], ["UE-BASIC"])
		self.assertEqual(rechnung.net_total, 2.5)

	def test_abo_anlegen_wiederholbar(self):
		kunde = self._kunde("Testträger Gewonnen")
		name = abo.abo_anlegen(kunde, "premium", "jahr", "2027-03-20")
		doc = frappe.get_doc("Subscription", name)
		self.assertEqual((doc.tc_paket, doc.tc_laufzeit, doc.tc_abo_art), ("Premium", abo.JAHR, abo.HAUPT))
		self.assertEqual([p.plan for p in doc.plans], [abo.PLAN_GRUNDGEBUEHR])
		self.assertEqual(getdate(doc.start_date), getdate("2027-03-01"))
		self.assertEqual(abo.abo_anlegen(kunde, "basic"), name)
		self.assertRaises(frappe.ValidationError, abo.abo_anlegen, self._kunde("Testträger Falsch"), "gold")

	def test_jahresvertrag_verlaengern(self):
		doc = self._abo(tc_laufzeit=abo.JAHR)
		frappe.db.set_value("Subscription", doc.name, {"tc_laufzeitbeginn": "2025-01-01", "tc_laufzeitende": "2025-12-31"})
		abo.jahresvertraege_verlaengern()
		doc.reload()
		self.assertEqual(str(doc.tc_laufzeitbeginn), "2026-01-01")
		self.assertEqual(str(doc.tc_laufzeitende), "2026-12-31")
		self.assertEqual(doc.tc_nachlass, 20)
		frappe.db.set_value("Subscription", doc.name, {"tc_laufzeitende": "2025-12-31", "tc_nicht_verlaengern": 1})
		abo.jahresvertraege_verlaengern()
		doc.reload()
		self.assertEqual((doc.tc_laufzeit, doc.tc_nachlass, doc.tc_laufzeitende), (abo.MONAT, 0, None))

	def test_einrichtung_wiederholbar(self):
		vorher = {dt: frappe.db.count(dt) for dt in ("Custom Field", "Property Setter", "Subscription Plan", "Item")}
		abo_einrichtung.einrichten()
		self.assertEqual(vorher, {dt: frappe.db.count(dt) for dt in vorher})
		self.assertEqual(frappe.db.get_single_value("Subscription Settings", "prorate"), 0)
		self.assertEqual(frappe.db.get_value("Subscription Plan", abo.PLAN_PLATZHALTER, "cost"), 0)
