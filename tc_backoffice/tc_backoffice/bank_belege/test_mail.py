"""Eingangsrechnungen per E-Mail: Anhänge werden Belege. Der Abruf vom Postfach ist eine Attrappe:
Frappe verarbeitet eine fertige Mail (RFC 822) genau wie nach einem IMAP-Abruf."""

from email.message import EmailMessage
from unittest.mock import patch

import frappe
from frappe.email.receive import InboundMail
from frappe.tests import IntegrationTestCase

from tc_backoffice.bank_belege import mail
from tc_backoffice.bank_belege.test_bank_belege import pdf
from tc_backoffice.einrichtung import einrichten

KONTO = "TC Test Rechnungen"
FELDER = ("belege_mail_aktiv", "belege_mail_konto", "ki_aktiv")
PDF = pdf()


def bild(format_: str) -> bytes:
	from io import BytesIO

	from PIL import Image

	puffer = BytesIO()
	Image.new("RGB", (8, 8), "white").save(puffer, format=format_)
	return puffer.getvalue()


PNG = bild("PNG")


def konto(name=KONTO, adresse="rechnungen-test@example.org") -> str:
	if not frappe.db.exists("Email Account", name):
		frappe.get_doc(
			{
				"doctype": "Email Account",
				"email_account_name": name,
				"email_id": adresse,
				"enable_incoming": 0,
				"enable_outgoing": 0,
				"awaiting_password": 0,
			}
		).insert(ignore_permissions=True)
	return name


def rohmail(betreff: str, anhaenge: list[tuple[str, bytes, str]], an="rechnungen-test@example.org") -> bytes:
	m = EmailMessage()
	m["From"] = "Lieferant Beispiel <buchhaltung@lieferant-beispiel.example.org>"
	m["To"] = an
	m["Subject"] = betreff
	m["Message-ID"] = f"<{frappe.generate_hash(length=16)}@lieferant-beispiel.example.org>"
	m.set_content("Anbei unsere Rechnung.")
	for name, inhalt, typ in anhaenge:
		haupt, unter = typ.split("/")
		m.add_attachment(inhalt, maintype=haupt, subtype=unter, filename=name)
	return m.as_bytes()


def empfangen(roh: bytes, konto_name=KONTO) -> str:
	"""Wie nach dem Abruf: InboundMail legt die Kommunikation samt Anhängen an."""
	with patch("tc_backoffice.bank_belege.mail.frappe.enqueue") as enqueue:
		comm = InboundMail(roh, frappe.get_doc("Email Account", konto_name)).process()
	return comm.name, enqueue


class TestBelegeAusMail(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()
		konto()
		konto("TC Test Support", "support-test@example.org")

	def setUp(self):
		self.vorher = {f: frappe.db.get_single_value("TC Einstellungen", f) for f in FELDER}
		self.schalter(1)

	def tearDown(self):
		frappe.db.set_single_value("TC Einstellungen", self.vorher)
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def schalter(self, aktiv: int):
		frappe.db.set_single_value("TC Einstellungen", {"belege_mail_aktiv": aktiv, "belege_mail_konto": KONTO, "ki_aktiv": 0})
		frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")

	def test_pdf_wird_beleg_logo_nicht(self):
		comm, enqueue = empfangen(rohmail("Rechnung 4711", [("rechnung-4711.pdf", PDF, "application/pdf"), ("logo.png", PNG, "image/png")]))
		enqueue.assert_called_once()
		self.assertEqual(enqueue.call_args.kwargs["communication"], comm)
		neu = mail.belege_aus_mail(comm)
		self.assertEqual(len(neu), 1)
		beleg = frappe.get_doc("TC Beleg", neu[0])
		self.assertEqual(beleg.quelle, "E-Mail")
		self.assertEqual(beleg.status, "Neu")
		self.assertEqual(beleg.kommunikation, comm)
		self.assertFalse(beleg.purchase_invoice)
		self.assertTrue(beleg.datei.endswith(".pdf"))
		self.assertEqual(frappe.db.get_value("File", {"file_url": beleg.datei}, "attached_to_name"), beleg.name)

	def test_nur_einmal(self):
		comm, _ = empfangen(rohmail("Rechnung 4712", [("a.pdf", PDF, "application/pdf"), ("b.xml", b"<Invoice/>", "application/xml")]))
		self.assertEqual(len(mail.belege_aus_mail(comm)), 2)
		self.assertEqual(mail.belege_aus_mail(comm), [])
		self.assertEqual(frappe.db.count("TC Beleg", {"kommunikation": comm}), 2)

	def test_foto_ohne_pdf_wird_beleg(self):
		comm, _ = empfangen(rohmail("Quittung Taxi", [("quittung.jpg", bild("JPEG"), "image/jpeg")]))
		self.assertEqual(len(mail.belege_aus_mail(comm)), 1)

	def test_schalter_aus_oder_anderes_postfach(self):
		self.schalter(0)
		comm, enqueue = empfangen(rohmail("Rechnung 4713", [("c.pdf", PDF, "application/pdf")]))
		enqueue.assert_not_called()
		self.assertEqual(mail.belege_aus_mail(comm), [])
		self.schalter(1)
		comm, enqueue = empfangen(rohmail("Frage", [("d.pdf", PDF, "application/pdf")], an="support-test@example.org"), "TC Test Support")
		enqueue.assert_not_called()
		self.assertEqual(mail.belege_aus_mail(comm), [])

	def test_schalter_ab_werk_aus(self):
		self.assertEqual(frappe.get_meta("TC Einstellungen").get_field("belege_mail_aktiv").default, "0")

	def test_kaputter_anhang_haelt_die_anderen_nicht_auf(self):
		comm, _ = empfangen(rohmail("Rechnung 4714", [("gut.pdf", PDF, "application/pdf"), ("zweite.pdf", PDF, "application/pdf")]))
		echt = mail._beleg
		aufrufe = []

		def einmal_kaputt(communication, anhang, company):
			aufrufe.append(anhang.file_name)
			if len(aufrufe) == 1:
				raise frappe.ValidationError("kaputt")
			return echt(communication, anhang, company)

		with patch("tc_backoffice.bank_belege.mail._beleg", side_effect=einmal_kaputt):
			neu = mail.belege_aus_mail(comm)
		self.assertEqual(len(neu), 1)
		self.assertEqual(len(mail.belege_aus_mail(comm)), 1)  # der kaputte kommt beim nächsten Lauf
