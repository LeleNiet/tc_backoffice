"""Eingangsrechnungen per E-Mail (Plan, Eingangsrechnungen, Belege und Bank, Schritt 1).

Das Postfach rechnungen@ ist ein gewöhnliches E-Mail-Konto von Frappe mit Abruf (IMAP). Kommt eine
Mail dort an, wird jeder passende Anhang ein TC Beleg im Status „Neu“ mit der Quelle „E-Mail“.
Danach gilt der übliche Weg: E-Rechnungen ohne KI, sonst Auslesen mit der KI, Prüfung, Freigabe
durch einen Menschen. Die Mail selbst löst nie eine Buchung oder Zahlung aus.

Schalter und Postfach in den TC Einstellungen (ab Werk aus). Jeder Anhang wird höchstens einmal
ein Beleg, auch wenn die Mail erneut abgerufen oder der Lauf wiederholt wird.
"""

import os

import frappe

from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen

DOKUMENTE = {".pdf", ".xml"}
BILDER = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic"}


def zustaendig(comm) -> bool:
	e = einstellungen()
	return bool(
		e.get("belege_mail_aktiv")
		and e.get("belege_mail_konto")
		and comm.get("communication_medium") == "Email"
		and comm.get("sent_or_received") == "Received"
		and comm.get("email_account") == e.belege_mail_konto
	)


def mail_eingegangen(doc, method=None):
	"""Hook Communication.after_insert. Die Anhänge speichert Frappe erst nach dem Anlegen der Mail,
	deshalb läuft die Übernahme im Hintergrund nach dem Festschreiben."""
	if zustaendig(doc):
		frappe.enqueue(
			"tc_backoffice.bank_belege.mail.belege_aus_mail",
			communication=doc.name,
			enqueue_after_commit=True,
			queue="short",
		)


def _endung(name: str) -> str:
	return os.path.splitext((name or "").lower())[1]


def anhaenge(communication: str) -> list[dict]:
	"""Anhänge, die Belege werden. Bilder nur, wenn die Mail kein PDF und kein XML hat: sonst sind
	es meist Logos oder Unterschriften aus dem Text der Mail."""
	dateien = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Communication", "attached_to_name": communication, "is_folder": 0},
		fields=["name", "file_name", "file_url"],
		order_by="creation asc",
	)
	dokumente = [d for d in dateien if _endung(d.file_name) in DOKUMENTE]
	return dokumente or [d for d in dateien if _endung(d.file_name) in BILDER]


def belege_aus_mail(communication: str) -> list[str]:
	comm = frappe.get_doc("Communication", communication)
	if not zustaendig(comm):
		return []
	from tc_backoffice.einrichtung.grunddaten import firma

	neu = []
	for anhang in anhaenge(communication):
		if frappe.db.exists("TC Beleg", {"mail_anhang": anhang.name}):
			continue
		frappe.db.savepoint("tc_beleg_mail")
		try:
			neu.append(_beleg(communication, anhang, firma()))
		except Exception:
			frappe.db.rollback(save_point="tc_beleg_mail")
			frappe.log_error(title="TC Beleg aus E-Mail nicht angelegt", reference_doctype="Communication", reference_name=communication)
	if neu:
		comm.add_comment("Comment", frappe._("Als Beleg übernommen: {0}").format(", ".join(neu)))
	return neu


def _beleg(communication: str, anhang: dict, company: str) -> str:
	quelle = frappe.get_doc("File", anhang.name)
	datei = frappe.get_doc(
		{"doctype": "File", "file_name": anhang.file_name, "content": quelle.get_content(), "is_private": 1}
	).insert(ignore_permissions=True)
	beleg = frappe.get_doc(
		{
			"doctype": "TC Beleg",
			"quelle": "E-Mail",
			"company": company,
			"kommunikation": communication,
			"mail_anhang": anhang.name,
			"datei": datei.file_url,
		}
	).insert(ignore_permissions=True)
	datei.db_set({"attached_to_doctype": "TC Beleg", "attached_to_name": beleg.name})
	return beleg.name
