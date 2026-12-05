"""BO-14: Vertrag und Unterschrift. Documenso nur als Attrappe, erfundene Personen (@beispiel.invalid)."""

import os
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from tc_backoffice import vertrag
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung.test_rechte import person
from tc_backoffice.einrichtung.test_vertrieb import deal, vertrag_felder

URL = "https://documenso.beispiel.invalid"
SCHLUESSEL = "api_attrappe"
GEHEIMNIS = "geheimnis-attrappe"


def _pdf() -> bytes:
	"""Leeres, gültiges PDF als Ersatz für das versiegelte Dokument."""
	from io import BytesIO

	from pypdf import PdfWriter

	schreiber, puffer = PdfWriter(), BytesIO()
	schreiber.add_blank_page(width=595, height=842)
	schreiber.add_metadata({"/Title": "Attrappe mit Signaturprotokoll"})
	schreiber.write(puffer)
	return puffer.getvalue()


PDF = _pdf()


class Antwort:
	def __init__(self, status: int, daten=None, inhalt: bytes | None = None):
		self.status_code = status
		self._daten = daten
		self.content = inhalt if inhalt is not None else (b"{}" if daten is not None else b"")
		self.ok = status < 400

	def json(self):
		return self._daten


class Attrappe:
	"""Documenso im Kleinen: Vorlagen erzeugen Dokumente, Status wird von außen gesetzt."""

	def __init__(self):
		self.dokumente = {}
		self.aufrufe = []
		self.naechste_id = 7000

	def __call__(self, methode, url, json=None, params=None, headers=None, timeout=None):
		pfad = url.removeprefix(URL)
		self.aufrufe.append((methode, pfad, json))
		if headers.get("Authorization") != f"Bearer {SCHLUESSEL}":
			return Antwort(401, {"message": "Unauthorized"})
		teile = pfad.strip("/").split("/")
		if methode == "POST" and pfad.endswith("/generate-document"):
			self.naechste_id += 1
			empfaenger = json["recipients"][0]
			self.dokumente[self.naechste_id] = {
				"id": self.naechste_id,
				"status": "DRAFT",
				"completedAt": None,
				"recipients": [
					{
						"id": self.naechste_id * 10,
						"email": empfaenger["email"],
						"name": empfaenger["name"],
						"role": "SIGNER",
						"signingStatus": "NOT_SIGNED",
						"signedAt": None,
					}
				],
			}
			return Antwort(
				200,
				{
					"documentId": self.naechste_id,
					"recipients": [
						{
							"recipientId": self.naechste_id * 10,
							"email": empfaenger["email"],
							"name": empfaenger["name"],
							"role": "SIGNER",
						}
					],
				},
			)
		kennung = int(teile[3])
		dok = self.dokumente.get(kennung)
		if not dok:
			return Antwort(404, {"message": "Document not found"})
		if methode == "POST" and pfad.endswith("/send"):
			dok["status"] = "PENDING"
			return Antwort(200, {"id": kennung, "status": "PENDING"})
		if methode == "POST" and pfad.endswith("/resend"):
			return Antwort(200, {"message": "Document resend successfully initiated"})
		if methode == "GET" and pfad.endswith("/download"):
			return (
				Antwort(200, inhalt=PDF)
				if dok["status"] == "COMPLETED"
				else Antwort(400, {"message": "Document is not completed yet."})
			)
		if methode == "GET":
			return Antwort(200, dok)
		return Antwort(405, {"message": "?"})

	def unterschreiben(self, kennung: int, email: str | None = None):
		dok = self.dokumente[kennung]
		dok["status"] = "COMPLETED"
		dok["completedAt"] = "2026-12-05T10:30:00.000Z"
		for e in dok["recipients"]:
			e.update({"signingStatus": "SIGNED", "signedAt": "2026-12-05T10:29:00.000Z"})
			if email:
				e["email"] = email


def meldung(kennung: int, ereignis: str = "DOCUMENT_COMPLETED", geheimnis: str | None = GEHEIMNIS) -> dict:
	daten = {
		"event": ereignis,
		"payload": {"id": kennung, "status": "COMPLETED"},
		"createdAt": "2026-12-05T10:30:01.000Z",
	}
	return vertrag.meldung_annehmen(geheimnis, daten)


def vorlage(titel: str, fassung: str, reihenfolge: int, aktiv: int = 1):
	if frappe.db.exists("TC Vertragsvorlage", titel):
		frappe.db.set_value(
			"TC Vertragsvorlage", titel, {"fassung": fassung, "aktiv": aktiv, "reihenfolge": reihenfolge}
		)
		return
	frappe.get_doc(
		{
			"doctype": "TC Vertragsvorlage",
			"titel": titel,
			"fassung": fassung,
			"aktiv": aktiv,
			"reihenfolge": reihenfolge,
			"documenso_vorlage": 11 + reihenfolge,
			"documenso_empfaenger": 1,
		}
	).insert(ignore_permissions=True)


def schalter(aktiv: int):
	doc = frappe.get_single("TC Einstellungen")
	doc.update(
		{
			"documenso_aktiv": aktiv,
			"documenso_url": URL,
			"gewonnen_nur_mit_unterschrift": 1,
			"vertrag_erinnerung_tage": "3,7",
		}
	)
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")


class TestVertrag(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		for v in frappe.get_all("TC Vertragsvorlage", pluck="name"):
			frappe.db.set_value("TC Vertragsvorlage", v, "aktiv", 0)
		vorlage("Test Vertrag mit AGB", "T-2026-12", 1)
		vorlage("Test AV-Vertrag", "T-AV-2026-12", 2)
		frappe.db.commit()

	def setUp(self):
		self.umgebung = patch.dict(
			os.environ, {"TC_DOCUMENSO_SCHLUESSEL": SCHLUESSEL, "TC_DOCUMENSO_GEHEIMNIS": GEHEIMNIS}
		)
		self.umgebung.start()
		self.attrappe = Attrappe()
		self.netz = patch("tc_backoffice.vertrag.requests.request", self.attrappe)
		self.netz.start()
		self.warteschlange = patch("frappe.enqueue")
		self.enqueue = self.warteschlange.start()
		schalter(1)

	def tearDown(self):
		# Der Ablauf schreibt fest (commit): Schalter für andere Tests wieder aus.
		schalter(0)
		self.warteschlange.stop()
		self.netz.stop()
		self.umgebung.stop()

	def deal_im_vertrag(self, kurz: str):
		d = deal(organization_name=f"Testträger Vertrag {kurz}", email=f"deal-{kurz}@beispiel.invalid")
		d.update(
			{
				"status": "Demo",
				"tc_einwaende": "keine",
				"tc_wettbewerber": "keiner",
				"tc_entscheidungsweg": "GF",
			}
		)
		d.save()
		d.update(
			{
				"status": "Vertrag",
				**vertrag_felder(),
				"tc_unterzeichner_name": f"Uta Unterzeichnerin {kurz}",
				"tc_unterzeichner_email": f"unterzeichner-{kurz}@beispiel.invalid",
				"tc_kurzname": f"vertrag{kurz}",
			}
		)
		d.save()
		return d

	def versendet(self, kurz: str):
		d = self.deal_im_vertrag(kurz)
		name = vertrag.senden(d.name)
		return d, frappe.get_doc("TC Vertrag", name)

	# --- Versand ---------------------------------------------------------------------------

	def test_stufe_vertrag_stoesst_versand_an(self):
		d = self.deal_im_vertrag("stoss")
		aufrufe = [
			c
			for c in self.enqueue.call_args_list
			if c.args and c.args[0] == "tc_backoffice.vertrag.senden_im_hintergrund"
		]
		self.assertEqual(len(aufrufe), 1)
		self.assertEqual(aufrufe[0].kwargs["deal"], d.name)

	def test_versand_baut_paket_mit_fassungen(self):
		d, v = self.versendet("paket")
		self.assertEqual(v.status, "Versendet")
		self.assertEqual([z.fassung for z in v.dokumente], ["T-2026-12", "T-AV-2026-12"])
		self.assertIn("T-2026-12", v.fassungen)
		self.assertTrue(
			all(z.status == "Versendet" and z.documenso_id and z.empfaenger_id for z in v.dokumente)
		)
		erzeugt = [a for a in self.attrappe.aufrufe if a[1].endswith("/generate-document")]
		self.assertEqual(len(erzeugt), 2)
		self.assertEqual(erzeugt[0][2]["recipients"][0]["email"], "unterzeichner-paket@beispiel.invalid")
		self.assertEqual(len([a for a in self.attrappe.aufrufe if a[1].endswith("/send")]), 2)
		# zweiter Versand: abgewiesen, nichts Neues in Documenso
		self.assertRaises(frappe.ValidationError, vertrag.senden, d.name)
		self.assertEqual(len(self.attrappe.dokumente), 2)

	def test_abgebrochener_versand_wird_fortgesetzt(self):
		d = self.deal_im_vertrag("weiter")
		echt = self.attrappe.__call__

		def zweites_scheitert(methode, url, **kw):
			if url.endswith("/generate-document") and len(self.attrappe.dokumente) == 1:
				raise requests.ConnectionError("weg")
			return echt(methode, url, **kw)

		with patch("tc_backoffice.vertrag.requests.request", zweites_scheitert):
			self.assertRaises(vertrag.DocumensoFehler, vertrag.senden, d.name)
		self.assertEqual(frappe.db.get_value("TC Vertrag", {"deal": d.name}, "status"), "Entwurf")
		name = vertrag.senden(d.name)
		self.assertEqual(len(self.attrappe.dokumente), 2)  # das erste Dokument entsteht nicht doppelt
		self.assertEqual(frappe.db.get_value("TC Vertrag", name, "status"), "Versendet")

	def test_ohne_vertretungsbefugnis_kein_versand(self):
		d = self.deal_im_vertrag("befugnis")
		frappe.db.set_value("CRM Deal", d.name, "tc_vertretung_geprueft", 0)
		self.assertRaises(frappe.ValidationError, vertrag.senden, d.name)
		self.assertEqual(self.attrappe.aufrufe, [])

	def test_schalter_aus_kein_versand(self):
		d = self.deal_im_vertrag("aus")
		schalter(0)
		self.assertRaises(frappe.ValidationError, vertrag.senden, d.name)
		self.assertEqual(self.attrappe.aufrufe, [])

	# --- Meldung ---------------------------------------------------------------------------

	def test_gefaelschte_meldung_wird_abgewiesen(self):
		d, v = self.versendet("falsch")
		kennung = v.dokumente[0].documenso_id
		self.attrappe.unterschreiben(kennung)
		for geheimnis in ("falsch", "", None, GEHEIMNIS + " "):
			self.assertEqual(meldung(kennung, geheimnis=geheimnis)["ergebnis"], "abgewiesen")
			self.assertEqual(frappe.local.response.http_status_code, 401)
		# Ohne eingerichtetes Geheimnis gilt keine Meldung
		with patch.dict(os.environ, {"TC_DOCUMENSO_GEHEIMNIS": ""}):
			self.assertEqual(meldung(kennung)["ergebnis"], "abgewiesen")
		frappe.local.response.http_status_code = 200
		self.assertEqual(
			frappe.db.get_value("TC Vertragsdokument", {"documenso_id": kennung}, "status"), "Versendet"
		)
		self.assertNotEqual(frappe.db.get_value("CRM Deal", d.name, "status"), "Gewonnen")
		self.assertFalse([a for a in self.attrappe.aufrufe if a[0] == "GET"])  # nicht einmal nachgelesen

	def test_gefaelschte_meldung_ueber_http_wird_abgewiesen(self):
		antwort = requests.post(
			"http://localhost:8000/api/method/tc_backoffice.vertrag.documenso_meldung",
			json={"event": "DOCUMENT_COMPLETED", "payload": {"id": 1, "status": "COMPLETED"}},
			headers={"Host": frappe.local.site, vertrag.KOPF_GEHEIMNIS: "geraten"},
			timeout=10,
		)
		self.assertEqual(antwort.status_code, 401)

	def test_meldung_mit_geheimnis_aber_nicht_unterschrieben(self):
		"""Echtes Geheimnis, aber Documenso kennt keine Unterschrift: maßgeblich ist der nachgelesene Status."""
		d, v = self.versendet("offen")
		self.assertEqual(meldung(v.dokumente[0].documenso_id)["ergebnis"], "offen")
		self.assertEqual(meldung(424242)["ergebnis"], "unbekannt")
		self.assertNotEqual(frappe.db.get_value("CRM Deal", d.name, "status"), "Gewonnen")
		self.assertEqual(frappe.db.get_value("TC Vertrag", v.name, "status"), "Versendet")

	def test_echte_meldung_setzt_gewonnen_genau_einmal(self):
		d, v = self.versendet("echt")
		erstes, zweites = (z.documenso_id for z in v.dokumente)
		self.attrappe.unterschreiben(erstes)
		self.assertEqual(meldung(erstes)["ergebnis"], "unterschrieben")
		self.assertEqual(
			frappe.db.get_value("CRM Deal", d.name, "status"), "Vertrag"
		)  # AV-Vertrag fehlt noch
		self.attrappe.unterschreiben(zweites)
		self.assertEqual(meldung(zweites)["ergebnis"], "unterschrieben")
		self.assertEqual(frappe.db.get_value("CRM Deal", d.name, "status"), "Gewonnen")

		v.reload()
		self.assertEqual(v.status, "Unterschrieben")
		kunde = frappe.db.get_value("Customer", {"tc_crm_deal": d.name}, "name")
		self.assertTrue(kunde)
		self.assertEqual(v.kunde, kunde)
		self.assertEqual(frappe.db.get_value("Customer", kunde, "tc_vertrag"), v.name)
		self.assertIn("T-AV-2026-12", frappe.db.get_value("Customer", kunde, "tc_vertrag_fassungen"))
		pdfs = frappe.get_all(
			"File",
			filters={"attached_to_doctype": "Customer", "attached_to_name": kunde, "is_private": 1},
			pluck="name",
		)
		self.assertEqual(len(pdfs), 2)
		self.assertEqual(frappe.get_doc("File", pdfs[0]).get_content(), PDF)
		self.assertTrue(
			all(z.protokoll and "unterzeichner-echt@beispiel.invalid" in z.protokoll for z in v.dokumente)
		)

		# Wiederholte Meldungen ändern nichts mehr
		for kennung in (erstes, zweites, zweites):
			self.assertEqual(meldung(kennung)["ergebnis"], "bereits verarbeitet")
		self.assertEqual(frappe.db.count("Customer", {"tc_crm_deal": d.name}), 1)
		self.assertEqual(frappe.db.count("TC Produktauftrag", {"kunde": kunde, "art": "mandant_anlegen"}), 1)
		self.assertEqual(
			frappe.db.count("File", {"attached_to_doctype": "Customer", "attached_to_name": kunde}), 2
		)

	def test_falscher_unterzeichner_wird_nicht_uebernommen(self):
		_d, v = self.versendet("fremd")
		kennung = v.dokumente[0].documenso_id
		self.attrappe.unterschreiben(kennung, email="jemand-anderes@beispiel.invalid")
		self.assertRaises(frappe.ValidationError, meldung, kennung)
		frappe.db.rollback()
		self.assertEqual(
			frappe.db.get_value("TC Vertragsdokument", {"documenso_id": kennung}, "status"), "Versendet"
		)

	def test_abgelehnt_mit_aufgabe(self):
		d, v = self.versendet("nein")
		kennung = v.dokumente[0].documenso_id
		self.attrappe.dokumente[kennung]["status"] = "REJECTED"
		self.assertEqual(meldung(kennung, "DOCUMENT_REJECTED")["ergebnis"], "abgelehnt")
		self.assertEqual(frappe.db.get_value("TC Vertrag", v.name, "status"), "Abgelehnt")
		self.assertNotEqual(frappe.db.get_value("CRM Deal", d.name, "status"), "Gewonnen")
		self.assertTrue(
			frappe.db.exists("CRM Task", {"reference_docname": d.name, "title": ["like", f"%{v.name}%"]})
		)

	def test_andere_ereignisse_werden_ignoriert(self):
		_d, v = self.versendet("anderes")
		self.assertEqual(meldung(v.dokumente[0].documenso_id, "DOCUMENT_OPENED")["ergebnis"], "ignoriert")

	# --- Regeln am Deal ----------------------------------------------------------------------

	def test_gewonnen_von_hand_gesperrt(self):
		d = self.deal_im_vertrag("hand")
		d.status = "Gewonnen"
		self.assertRaises(frappe.ValidationError, d.save)
		d.reload()
		schalter(0)  # ohne Documenso bleibt „Gewonnen“ von Hand möglich (BO-05)
		d.status = "Gewonnen"
		d.save()
		self.assertEqual(d.status, "Gewonnen")

	# --- Erinnerung --------------------------------------------------------------------------

	def test_erinnerung_nach_3_und_7_tagen(self):
		_d, v = self.versendet("erinnern")

		def tage_zurueck(n):
			frappe.db.set_value("TC Vertrag", v.name, "versendet_am", add_days(now_datetime(), -n))

		def erinnert():
			return len([a for a in self.attrappe.aufrufe if a[1].endswith("/resend")])

		tage_zurueck(2)
		vertrag.erinnern()
		self.assertEqual(erinnert(), 0)
		tage_zurueck(3)
		vertrag.erinnern()
		self.assertEqual(erinnert(), 2)  # je Dokument eine Erinnerung
		vertrag.erinnern()
		self.assertEqual(erinnert(), 2)  # am selben Tag nicht noch einmal
		tage_zurueck(7)
		vertrag.erinnern()
		self.assertEqual(erinnert(), 4)
		tage_zurueck(20)
		vertrag.erinnern()
		self.assertEqual(erinnert(), 4)
		self.assertEqual(frappe.db.get_value("TC Vertrag", v.name, "erinnerungen"), 2)
		resend = [a for a in self.attrappe.aufrufe if a[1].endswith("/resend")]
		self.assertEqual(resend[0][2], {"recipients": [v.dokumente[0].empfaenger_id]})

	def test_erinnerung_nicht_nach_unterschrift(self):
		_d, v = self.versendet("fertig")
		for z in v.dokumente:
			self.attrappe.unterschreiben(z.documenso_id)
			meldung(z.documenso_id)
		frappe.db.set_value("TC Vertrag", v.name, "versendet_am", add_days(now_datetime(), -3))
		vertrag.erinnern()
		self.assertFalse([a for a in self.attrappe.aufrufe if a[1].endswith("/resend")])

	# --- Schlüssel und Rechte ----------------------------------------------------------------

	def test_schluessel_nur_aus_dem_container(self):
		with (
			patch.dict(os.environ, {"TC_DOCUMENSO_SCHLUESSEL": ""}),
			patch.dict(frappe.conf, {"tc_documenso_schluessel": None}),
		):
			self.assertRaises(vertrag.DocumensoFehler, vertrag.schluessel)
		meta = frappe.get_meta("TC Einstellungen")
		self.assertFalse(
			[f for f in meta.fields if f.fieldname.startswith("documenso") and f.fieldtype == "Password"]
		)

	def test_protokoll_ohne_personendaten(self):
		self.versendet("protokoll")
		for eintrag in frappe.get_all(
			"TC Schnittstellenprotokoll", filters={"pfad": ["like", "documenso %"]}, fields=["pfad", "fehler"]
		):
			self.assertNotIn("@", eintrag.pfad + (eintrag.fehler or ""))

	def test_rechte(self):
		_d, v = self.versendet("rechte")
		ae = person("vertrag-ae", "TC Vertrieb (AE)")
		sdr = person("vertrag-sdr", "TC SDR")
		gf = person("vertrag-gf", "TC Geschäftsführung")
		self.assertTrue(frappe.has_permission("TC Vertrag", "read", user=ae))
		self.assertFalse(frappe.has_permission("TC Vertrag", "write", user=ae))
		self.assertFalse(frappe.has_permission("TC Vertrag", "create", user=ae))
		self.assertFalse(frappe.has_permission("TC Vertrag", "read", user=sdr))
		self.assertFalse(frappe.has_permission("TC Vertrag", "write", user=gf))
		self.assertTrue(frappe.has_permission("TC Vertragsvorlage", "write", user=gf))
		self.assertFalse(frappe.has_permission("TC Vertragsvorlage", "write", user=ae))
		self.assertFalse(frappe.has_permission("TC Vertragsvorlage", "read", user=sdr))
		frappe.set_user(sdr)
		try:
			self.assertRaises(frappe.PermissionError, vertrag.vertrag_senden, v.deal)
		finally:
			frappe.set_user("Administrator")
