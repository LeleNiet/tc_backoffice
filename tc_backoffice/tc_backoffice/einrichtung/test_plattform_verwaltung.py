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


class _Grundlage(IntegrationTestCase):
	"""Simulator zurücksetzen, Produkt einschalten, SIM-00001 abgleichen."""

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


class TestPlattformVerwaltung(_Grundlage):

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


class TestPlattformVerwaltungNachtrag(_Grundlage):
	"""Träger anlegen (Testträger), Übergabe der Daten, Paket wechseln mit „Gilt ab“, Glocke."""

	def _testtraeger(self, **extra):
		kurz = "test-" + frappe.generate_hash(length=6).lower()
		werte = {"art": "test", "name": f"Testträger {kurz}", "kurzname": kurz, "zeitzone": "Europe/Berlin", "strasse": "Beispielweg 1",
		         "plz": "10115", "ort": "Berlin", "email": "traeger@example.invalid", "rechtsform": "gGmbH", "paket": "premium",
		         "paket_ab": frappe.utils.today(), "weg": "manuell", "gf_vorname": "Erika", "gf_nachname": "Beispiel",
		         "gf_email": "gf@example.invalid"} | extra
		return traeger.anlegen(werte), kurz

	def test_testtraeger_anlegen(self):
		ergebnis, kurz = self._testtraeger()
		kn = ergebnis["kundennummer"]
		self.assertEqual(kn, f"TEST-{kurz}")
		self.assertEqual(ergebnis["einladung"], "erfasst", "Testträger: Einladung nur erfasst, kein Versand")
		st = frappe.get_doc("TC Mandantenstatus", kn)
		self.assertEqual((st.zustand, st.paket, st.traeger_name), ("test", "premium", f"Testträger {kurz}"))
		self.assertEqual(traeger.akte(kn)["akte"]["zeitzone"], "Europe/Berlin")
		# Echte Träger entstehen im CRM
		with self.assertRaises(frappe.ValidationError):
			traeger.anlegen({"art": "echt", "name": "X"})
		# Pflichtangaben und Form
		for falsch in ({"plz": "123"}, {"gf_email": "keine-adresse"}, {"kurzname": "A B"}, {"paket": "gold"}, {"weg": None}, {"strasse": ""}):
			with self.subTest(falsch=falsch), self.assertRaises(frappe.ValidationError):
				self._testtraeger(**falsch)
		# Vertrieb darf keinen Testträger anlegen
		frappe.set_user(self.vertrieb)
		with self.assertRaises(frappe.PermissionError):
			self._testtraeger()

	def test_wechsel_ab_nach_vertrag(self):
		self.assertEqual(traeger.wechsel_ab("basic", "ultra", "2027-03-10")[0], frappe.utils.getdate("2027-03-10"))
		self.assertEqual(traeger.wechsel_ab("ultra", "basic", "2027-03-10")[0], frappe.utils.getdate("2027-04-16"))
		self.assertEqual(traeger.wechsel_ab("ultra", "basic", "2027-03-15")[0], frappe.utils.getdate("2027-04-16"))
		self.assertEqual(traeger.wechsel_ab("ultra", "basic", "2027-03-20")[0], frappe.utils.getdate("2027-05-01"))
		self.assertEqual(traeger.wechsel_ab("ultra", "basic", "2027-03-20", "2027-12-31"), (frappe.utils.getdate("2028-01-01"), True))

	def test_paket_wechseln_testtraeger_mit_vorschau(self):
		ergebnis, _kurz = self._testtraeger(paket="ultra")
		kn = ergebnis["kundennummer"]
		v = traeger.wechsel_vorschau(kn, "basic")
		self.assertFalse(v["upgrade"])
		ultra_only = [z.bezeichnung for z in frappe.get_single("TC Pakete").funktionen if z.ultra and not z.basic]
		self.assertEqual(sorted(v["wegfallend"]), sorted(ultra_only))
		antwort = traeger.paket_wechseln(kn, "basic")
		self.assertEqual(antwort["ab"], v["ab"], "Vorschau und Produkt rechnen denselben Tag")
		st = frappe.get_doc("TC Mandantenstatus", kn)
		self.assertEqual((st.paket, st.naechstes_paket), ("ultra", "basic"))
		traeger.wechsel_zuruecknehmen(kn, "Versehen beim Wechsel")
		self.assertFalse(frappe.db.get_value("TC Mandantenstatus", kn, "naechstes_paket"))
		# Echter Träger ohne Kunde: nur über das Abo
		with self.assertRaises(frappe.ValidationError):
			traeger.paket_wechseln(KN, "ultra")

	def test_uebergabe_vor_dem_loeschen(self):
		self.assertFalse(traeger.akte(KN)["akte"]["loeschen"]["uebergabe"]["erfasst"])
		morgen = frappe.utils.add_days(frappe.utils.today(), 1)
		with self.assertRaises(frappe.ValidationError):
			traeger.uebergabe_erfassen(KN, "EXPORT", morgen)
		with self.assertRaises(frappe.ValidationError):
			traeger.uebergabe_erfassen(KN, "PER_POST", frappe.utils.today())
		traeger.uebergabe_erfassen(KN, "VERZICHT", frappe.utils.today())
		u = traeger.akte(KN)["akte"]["loeschen"]["uebergabe"]
		self.assertEqual((u["erfasst"], u["weg"], u["nachweis"]), (True, "VERZICHT", False))
		datei = frappe.get_doc({"doctype": "File", "file_name": "nachweis.pdf", "content": _pdf(), "is_private": 1}).insert()
		traeger.uebergabe_erfassen(KN, "EXPORT", frappe.utils.today(), datei.file_url)
		self.assertTrue(traeger.akte(KN)["akte"]["loeschen"]["uebergabe"]["nachweis"])
		# Testträger brauchen keine Übergabe; Vertrieb darf nicht erfassen
		ergebnis, _kurz = self._testtraeger()
		self.assertTrue(traeger.akte(ergebnis["kundennummer"])["akte"]["loeschen"]["test"])
		with self.assertRaises(frappe.ValidationError):
			traeger.uebergabe_erfassen(ergebnis["kundennummer"], "EXPORT", frappe.utils.today())
		frappe.set_user(self.vertrieb)
		with self.assertRaises(frappe.PermissionError):
			traeger.uebergabe_erfassen(KN, "EXPORT", frappe.utils.today())

	def test_glocke(self):
		from tc_backoffice import glocke

		antrag = traeger.beantragen(KN, "einrichtung_zuruecksetzen", self.technik, bestaetigung="sim-1")
		offen = frappe.get_all("Notification Log", filters={"for_user": self.technik, "link": f"/app/tc-traeger/{KN}", "read": 0},
		                       fields=["subject", "email_content"])
		self.assertEqual(len(offen), 1)
		self.assertIn("Bestätigung von", offen[0].subject)
		self.assertIn("„Beispielträger 1“", offen[0].subject)
		self.assertEqual(offen[0].email_content, "In der Trägerakte prüfen und bestätigen.")
		traeger.antrag_entscheiden(KN, antrag["id"], "abbrechen")
		self.assertFalse(frappe.get_all("Notification Log", filters={"for_user": self.technik, "link": f"/app/tc-traeger/{KN}", "read": 0}))
		# Aktualisierung: „Neu im System“, einmal je Person, ohne Punkt an der Glocke; Absagen nimmt sie wieder heraus
		akt = frappe.get_doc({"doctype": "TC Aktualisierung", "beginn": frappe.utils.add_days(frappe.utils.now_datetime(), 3),
		                      "ende": frappe.utils.add_days(frappe.utils.now_datetime(), 3.1), "zustand": "Entwurf"}).insert()
		glocke.aktualisierung_angekuendigt(akt.name)
		glocke.aktualisierung_angekuendigt(akt.name)
		logs = frappe.get_all("Notification Log", filters={"document_type": "TC Aktualisierung", "document_name": akt.name, "for_user": self.technik},
		                      fields=["subject", "read", "link"])
		self.assertEqual(len(logs), 1)
		self.assertEqual((logs[0].subject, logs[0].read, logs[0].link), ("Geplante Aktualisierung", 1, f"/app/tc-aktualisierung/{akt.name}"))
		self.assertFalse(frappe.get_all("Notification Log", filters={"document_name": akt.name, "for_user": self.vertrieb}))
		glocke.aktualisierung_abgesagt(akt.name)
		self.assertFalse(frappe.get_all("Notification Log", filters={"document_type": "TC Aktualisierung", "document_name": akt.name}))
