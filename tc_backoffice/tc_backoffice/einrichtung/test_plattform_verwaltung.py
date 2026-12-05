"""Plattform-Verwaltung in App Control (Träger, Trägerakte, KI, Nutzung, Löschprobelauf, Betreiberkonten) gegen den Simulator."""

import os
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import abgleich, plattform_verwaltung, traeger
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_produkt import SIM, sim
from tc_backoffice.einrichtung.test_rechte import person

KN = "SIM-00001"


def _pdf():
	"""Kleinstes gültiges PDF (eine leere Seite), Frappe prüft PDFs beim Ablegen."""
	from io import BytesIO

	from pypdf import PdfWriter

	schreiber = PdfWriter()
	schreiber.add_blank_page(width=200, height=200)
	puffer = BytesIO()
	schreiber.write(puffer)
	return puffer.getvalue()


class TestPlattformVerwaltung(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		cls.technik = person("technik", "TC Technik und Betrieb")
		cls.vertrieb = person("ae", "TC Vertrieb (AE)")

	def setUp(self):
		frappe.set_user("Administrator")
		self.umgebung = patch.dict(os.environ, {"TC_PRODUKT_SCHLUESSEL": "sim-schluessel"})
		self.umgebung.start()
		doc = frappe.get_single("TC Einstellungen")
		doc.produkt_aktiv = 1
		doc.produkt_url = SIM + "/api/betreiber/v1"
		doc.save()
		sim("/sim/zuruecksetzen")
		abgleich.einzeln(KN)

	def tearDown(self):
		frappe.set_user("Administrator")
		self.umgebung.stop()
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	# --- Träger ------------------------------------------------------------------------------

	def test_liste_und_akte(self):
		liste = traeger.liste()
		zeile = next(z for z in liste["zeilen"] if z.name == KN)
		self.assertEqual(zeile.zustand, "aktiv")
		self.assertEqual(zeile.traeger, "Beispielträger 1", "Liste zeigt den Namen aus der Plattform wie die Akte")
		self.assertTrue(liste["darf_handeln"])
		akte = traeger.akte(KN)
		self.assertIsNone(akte["fehler"])
		self.assertEqual(akte["akte"]["name"], "Beispielträger 1")
		self.assertEqual(akte["akte"]["zugang"]["stand"], "aktiv")
		self.assertEqual(len(akte["akte"]["quellen"][0]["schritte"]), 6)
		self.assertEqual(akte["akte"]["pruefpunkte"]["gesamt"], 7)
		self.assertTrue(akte["rechte"]["gefahr"])

	def test_bearbeiten_mit_stand(self):
		stand = traeger.akte(KN)["akte"]["stand"]
		traeger.bearbeiten(KN, "Beispielträger Eins", stand)
		self.assertEqual(traeger.akte(KN)["akte"]["name"], "Beispielträger Eins")
		# Alter Stand: jemand hat inzwischen geändert
		with self.assertRaises(frappe.ValidationError):
			traeger.bearbeiten(KN, "Noch ein Name", "0")

	def test_sperren_und_entsperren(self):
		stand = traeger.akte(KN)["akte"]["stand"]
		traeger.zustand_aendern(KN, "sperren", stand)
		self.assertEqual(frappe.db.get_value("TC Mandantenstatus", KN, "zustand"), "gesperrt")
		stand = traeger.akte(KN)["akte"]["stand"]
		traeger.zustand_aendern(KN, "entsperren", stand, ziel="aktiv")
		self.assertEqual(frappe.db.get_value("TC Mandantenstatus", KN, "zustand"), "aktiv")

	def test_loeschen_nur_mit_zweiter_person(self):
		# Gleiche Person geht nicht
		with self.assertRaises(frappe.ValidationError):
			traeger.beantragen(KN, "loeschen", "Administrator", bestaetigung="sim-1")
		# Falscher Kurzname geht nicht
		with self.assertRaises(frappe.ValidationError):
			traeger.beantragen(KN, "loeschen", self.technik, bestaetigung="falsch")
		antrag = traeger.beantragen(KN, "loeschen", self.technik, bestaetigung="sim-1", grund="Vertrag beendet")
		self.assertEqual(antrag["zustand"], "wartet")
		self.assertEqual(traeger.akte(KN)["antraege"][0]["id"], antrag["id"])
		# Die antragstellende Person kann nicht selbst bestätigen
		with self.assertRaises(frappe.ValidationError):
			traeger.antrag_entscheiden(KN, antrag["id"], "bestaetigen")
		frappe.set_user(self.technik)
		ergebnis = traeger.antrag_entscheiden(KN, antrag["id"], "bestaetigen")
		self.assertEqual(ergebnis["zustand"], "ausgefuehrt")
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("TC Mandantenstatus", KN, "zustand"), "gesperrt")
		self.assertEqual(traeger.loeschbestaetigung(KN)["freigegeben_von"], self.technik)

	def test_notfallweg_mit_antrag(self):
		datei = frappe.get_doc({"doctype": "File", "file_name": "antrag.pdf", "content": _pdf(), "is_private": 1}).insert()
		with self.assertRaises(frappe.ValidationError):
			traeger.beantragen(KN, "notfallweg", self.technik, vertretung="Beispiel Vorstand", antrag_vom=frappe.utils.today(), antrag_pdf=datei.file_url)
		antrag = traeger.beantragen(KN, "notfallweg", self.technik, vertretung="Beispiel Vorstand", antrag_vom=frappe.utils.today(),
		                            antrag_pdf=datei.file_url, registerabgleich=1)
		self.assertTrue(antrag["pdf_da"])
		# Zugang aktiv: noch kein Link
		with self.assertRaises(frappe.ValidationError):
			traeger.zugang(KN, "link")
		frappe.set_user(self.technik)
		traeger.antrag_entscheiden(KN, antrag["id"], "bestaetigen")
		frappe.set_user("Administrator")
		self.assertEqual(traeger.akte(KN)["akte"]["zugang"]["stand"], "eingeladen")
		link = traeger.zugang(KN, "link")
		self.assertTrue(link["wert"].startswith("https://"))
		# Der Link steht nirgends im Protokoll
		for zeile in frappe.get_all("TC Schnittstellenprotokoll", fields=["pfad", "fehler"], limit=20, order_by="creation desc"):
			self.assertNotIn(link["wert"], f"{zeile.pfad} {zeile.fehler}")

	def test_antrag_abbrechen(self):
		antrag = traeger.beantragen(KN, "einrichtung_zuruecksetzen", self.technik, bestaetigung="sim-1")
		frappe.set_user(self.technik)
		with self.assertRaises(frappe.ValidationError):
			traeger.antrag_entscheiden(KN, antrag["id"], "abbrechen")
		frappe.set_user("Administrator")
		traeger.antrag_entscheiden(KN, antrag["id"], "abbrechen")
		self.assertEqual(traeger.akte(KN)["antraege"][0]["zustand"], "abgebrochen")

	def test_rechte(self):
		frappe.set_user(self.vertrieb)
		self.assertTrue(traeger.liste()["zeilen"])
		with self.assertRaises(frappe.PermissionError):
			traeger.zustand_aendern(KN, "sperren", "0")
		with self.assertRaises(frappe.PermissionError):
			traeger.beantragen(KN, "loeschen", "Administrator", bestaetigung="sim-1")
		with self.assertRaises(frappe.PermissionError):
			plattform_verwaltung.ki_uebersicht()
		with self.assertRaises(frappe.PermissionError):
			plattform_verwaltung.betreiber_deaktivieren("00000000-0000-0000-0000-000000000002")

	# --- KI ----------------------------------------------------------------------------------

	def test_ki_uebersicht(self):
		d = plattform_verwaltung.ki_uebersicht()
		self.assertEqual(d["traeger_gesamt"], 3)
		self.assertEqual(len(d["verlauf"]), 14)
		self.assertEqual(sum(z["anfragen"] for z in d["je_traeger"]), d["summe"]["anfragen"])

	def test_ki_einstellungen_mit_echtem_text(self):
		# Ohne vorheriges Abholen: die Seite liest den Stand selbst (frische Site zeigte sonst ein leeres Feld).
		frappe.db.set_single_value("TC KI Einstellungen", "aktueller_text", "")
		d = plattform_verwaltung.ki_einstellungen()
		self.assertIn("Du bist Smart", d["werte"]["aktueller_text"])
		self.assertTrue(d["fassungen"], "Fassung 1 aus dem Produkt fehlt")
		self.assertTrue(d["darf_pflegen"])

	def test_meldungen_und_rueckmeldungen(self):
		offen = [m for m in plattform_verwaltung.ki_meldungen() if not m["erledigt"]]
		plattform_verwaltung.ki_meldung_erledigen(offen[0]["id"])
		self.assertTrue(next(m for m in plattform_verwaltung.ki_meldungen() if m["id"] == offen[0]["id"])["erledigt"])
		r = plattform_verwaltung.rueckmeldungen()["eintraege"][0]
		neu = plattform_verwaltung.rueckmeldung_speichern(r["id"], r["version"], "ANGENOMMEN", prioritaet=2)
		self.assertEqual((neu["zustand"], neu["prioritaet"]), ("ANGENOMMEN", 2))
		with self.assertRaises(frappe.ValidationError):
			plattform_verwaltung.rueckmeldung_speichern(r["id"], r["version"], "ERLEDIGT")
		with self.assertRaises(frappe.ValidationError):
			plattform_verwaltung.rueckmeldung_speichern(r["id"], neu["version"], "ABGELEHNT")
		paket = plattform_verwaltung.rueckmeldungen_paket([r["id"]])
		self.assertEqual(paket["anzahl"], 1)
		plattform_verwaltung.rueckmeldung_loeschen(r["id"], "Doppelt erfasst")
		self.assertNotIn(r["id"], [x["id"] for x in plattform_verwaltung.rueckmeldungen()["eintraege"]])

	# --- Nutzung, Löschprobelauf, Betreiberkonten ---------------------------------------------

	def test_nutzung(self):
		d = plattform_verwaltung.nutzung()
		self.assertEqual(d["summe"]["traeger"], len(d["zeilen"]))
		self.assertGreater(d["summe"]["mitarbeitende"], 0)

	def test_loeschprobelauf(self):
		d = plattform_verwaltung.loeschprobelauf()
		self.assertTrue(d["lauf_am"])
		self.assertIn("platform_sessions", [t["tabelle"] for t in d["tabellen"]])

	def test_betreiberkonten(self):
		d = plattform_verwaltung.betreiber()
		self.assertEqual(len(d["konten"]), 3)
		eigenes = next(k for k in d["konten"] if k["eigenes"])
		with self.assertRaises(frappe.ValidationError):
			plattform_verwaltung.betreiber_deaktivieren(eigenes["id"])
		zweites = next(k for k in d["konten"] if k["aktiv"] and not k["eigenes"])
		self.assertFalse(plattform_verwaltung.betreiber_deaktivieren(zweites["id"])["aktiv"])
