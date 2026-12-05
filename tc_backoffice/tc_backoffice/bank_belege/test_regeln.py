"""Regeln ohne Datenbankzustand: Beträge, Summen, Kontoauszug, Revolut-Umsätze, Suchbegriffe."""

from decimal import Decimal

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice.bank_belege import kontoauszug, pruefung, revolut, zuordnung
from tc_backoffice.bank_belege.geld import betrag, gleich

CAMT = """<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"><BkToCstmrStmt><Stmt>
<Ntry><Amt Ccy="EUR">23.80</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts>
<BookgDt><Dt>2026-12-03</Dt></BookgDt><AcctSvcrRef>REF-0001</AcctSvcrRef>
<NtryDtls><TxDtls><Refs><EndToEndId>NOTPROVIDED</EndToEndId></Refs>
<RltdPties><Dbtr><Nm>Beispiel Bildung GmbH</Nm></Dbtr><DbtrAcct><Id><IBAN>DE02120300000000202051</IBAN></Id></DbtrAcct></RltdPties>
<RmtInf><Ustrd>Rechnung ACC-SINV-2026-00001</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>
<Ntry><Amt Ccy="EUR">119.00</Amt><CdtDbtInd>DBIT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts>
<BookgDt><Dt>2026-12-04</Dt></BookgDt>
<NtryDtls><TxDtls><RltdPties><Cdtr><Nm>Muster Bürobedarf</Nm></Cdtr></RltdPties>
<RmtInf><Ustrd>RE-4711</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>
<Ntry><Amt Ccy="EUR">5.00</Amt><CdtDbtInd>DBIT</CdtDbtInd><Sts><Cd>PDNG</Cd></Sts><BookgDt><Dt>2026-12-04</Dt></BookgDt></Ntry>
</Stmt></BkToCstmrStmt></Document>""".encode()


class TestRegeln(IntegrationTestCase):
	def test_betrag_centgenau(self):
		self.assertEqual(betrag("1.234,56"), Decimal("1234.56"))
		self.assertEqual(betrag("1,234.56"), Decimal("1234.56"))
		self.assertEqual(betrag(0.1), Decimal("0.10"))
		self.assertEqual(betrag(2.675), Decimal("2.68"))
		self.assertEqual(betrag("19,99 €"), Decimal("19.99"))
		self.assertIsNone(betrag("abc"))
		self.assertIsNone(betrag(None))
		self.assertTrue(gleich("100,00", 100))
		self.assertFalse(gleich("100,01", 100))
		self.assertTrue(gleich("100,01", 100, Decimal("0.01")))

	def _beleg(self, netto, steuer, brutto, positionen):
		return frappe._dict(
			netto=netto,
			steuer=steuer,
			brutto=brutto,
			positionen=[
				frappe._dict(beschreibung=f"P{i}", menge=m, einzelpreis=e, betrag=b)
				for i, (m, e, b) in enumerate(positionen)
			],
		)

	def test_summen_gehen_auf(self):
		beleg = self._beleg(100.10, 19.02, 119.12, [(3, 10.01, 30.03), (1, 70.07, 70.07)])
		self.assertEqual(pruefung.summen_pruefen(beleg), [])

	def test_summen_um_einen_cent_falsch(self):
		self.assertEqual(len(pruefung.summen_pruefen(self._beleg(100, 19, 119.01, [(1, 100, 100)]))), 1)
		self.assertEqual(len(pruefung.summen_pruefen(self._beleg(100, 19, 119, [(1, 99.99, 99.99)]))), 1)
		self.assertEqual(len(pruefung.summen_pruefen(self._beleg(100, 19, 119, [(2, 40, 100)]))), 1)
		self.assertEqual(
			pruefung.summen_pruefen(self._beleg(100, 19, 119.01, [(1, 100, 100)]), Decimal("0.01")), []
		)

	def test_summen_fehlende_werte(self):
		self.assertEqual(len(pruefung.summen_pruefen(self._beleg(None, 19, 119, []))), 1)

	def test_normalisieren(self):
		self.assertEqual(pruefung.normalisiere_iban("de89 3704 0044 0532 0130 00"), "DE89370400440532013000")
		self.assertEqual(pruefung.normalisiere_ust_id("de 123.456-789"), "DE123456789")

	def test_kontoauszug_camt(self):
		umsaetze = kontoauszug.lesen(CAMT)
		self.assertEqual(len(umsaetze), 2, "vorgemerkte Umsätze bleiben draußen")
		eingang, ausgang = umsaetze
		self.assertEqual(eingang.betrag, Decimal("23.80"))
		self.assertEqual(eingang.kennung, "REF-0001")
		self.assertEqual(eingang.referenz, "")
		self.assertEqual(eingang.partner_iban, "DE02120300000000202051")
		self.assertIn("ACC-SINV-2026-00001", eingang.text)
		self.assertEqual(ausgang.betrag, Decimal("-119.00"))
		self.assertTrue(ausgang.kennung.startswith("CAMT-"))
		self.assertEqual(
			kontoauszug.lesen(CAMT)[1].kennung, ausgang.kennung, "Kennung ohne Bankreferenz ist stabil"
		)

	def test_kontoauszug_lehnt_ab(self):
		self.assertRaises(kontoauszug.AuszugFehler, kontoauszug.lesen, b"kein xml")
		self.assertRaises(kontoauszug.AuszugFehler, kontoauszug.lesen, b"<Document xmlns='urn:x:camt.052'/>")
		boese = b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "y">]><Document xmlns="urn:camt.053">&x;</Document>'
		self.assertRaises(kontoauszug.AuszugFehler, kontoauszug.lesen, boese)

	def test_suchbegriffe(self):
		self.assertEqual(
			zuordnung.kandidaten_aus_text("Zahlung acc-sinv-2026-00001, danke", "RE 4711"),
			["ZAHLUNG", "ACC-SINV-2026-00001", "DANKE", "4711"],
		)

	def test_revolut_umsaetze(self):
		tx = {
			"id": "tx-1",
			"state": "completed",
			"created_at": "2026-12-01T10:00:00Z",
			"completed_at": "2026-12-02T10:00:00Z",
			"reference": "ACC-SINV-2026-00001",
			"legs": [
				{
					"leg_id": "l1",
					"account_id": "konto-a",
					"amount": 23.8,
					"currency": "EUR",
					"description": "Von Beispiel Bildung GmbH",
				}
			],
		}
		(u,) = revolut.umsaetze_aus(tx, "konto-a")
		self.assertEqual((u.kennung, u.datum, u.betrag), ("tx-1", "2026-12-02", Decimal("23.80")))
		self.assertEqual(revolut.umsaetze_aus(tx, "konto-b"), [])
		self.assertEqual(revolut.umsaetze_aus(dict(tx, state="pending"), None), [])
		zwei = dict(tx, legs=[*tx["legs"], dict(tx["legs"][0], leg_id="l2", amount=-23.8)])
		self.assertEqual([x.kennung for x in revolut.umsaetze_aus(zwei, "konto-a")], ["tx-1:l1", "tx-1:l2"])
