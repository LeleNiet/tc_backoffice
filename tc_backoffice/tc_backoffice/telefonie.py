"""BO-18: Anrufe aus sipgate am Kunden und am Ticket. Plan, „3. Support“.

sipgate.io meldet jeden Anruf an /api/method/tc_backoffice.telefonie.sipgate_meldung
(Push-API: newCall, answer, hangup). Daraus wird ein Anrufprotokoll von ERPNext („Call Log“):
ERPNext ordnet die Nummer dem Kontakt und dessen Kunden zu, der Anruf steht damit am Kunden.
Beim Klingeln bekommt Onboarding und Support das Anruffenster von ERPNext mit dem Kunden.
Ein Klick „Ticket anlegen“ macht aus dem Anruf ein Helpdesk-Ticket; der Anruf steht dann
auch am Ticket.

Die Push-API von sipgate signiert nicht. Deshalb gilt eine Meldung nur mit dem Geheimnis in
der Adresse (TC_SIPGATE_GEHEIMNIS, nur im Container), auf Wunsch zusätzlich nur von den
eingetragenen Absendern, nur bei eingeschaltetem Schalter, und jedes Ereignis eines Anrufs
wird genau einmal verarbeitet. Eine Meldung legt nur ein Protokoll an; Geld und Rechte
hängen nicht daran.

Die App frappe_sipgate gleicht daneben die Kontakte mit sipgate ab (eigene Einstellungen).
"""

import hmac
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import get_url, now_datetime, time_diff_in_seconds
from werkzeug.wrappers import Response

from tc_backoffice import geheimnis
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import (
	dienst_aktiv,
	einstellungen,
)

PFAD = "/api/method/tc_backoffice.telefonie.sipgate_meldung"
MEDIUM = "sipgate"
ROLLE_ANNAHME = "TC Onboarding Support"  # Leo oder Simon nehmen an (Plan, 3. Support)
ENDE = ("Completed", "Failed", "Busy", "No Answer", "Cancelled")
# Grund des Auflegens bei sipgate -> Status im Anrufprotokoll
GRUND = {
	"busy": "Busy",
	"cancel": "No Answer",
	"noAnswer": "No Answer",
	"congestion": "Failed",
	"notFound": "Failed",
	"forwarded": "Completed",
}
TICKETART = "Frage"


# --- Meldung von sipgate --------------------------------------------------------------------


def _xml(antwort: str = "", status: int = 200) -> Response:
	inhalt = '<?xml version="1.0" encoding="UTF-8"?>\n' + (antwort or "<Response/>")
	return Response(inhalt, status=status, content_type="application/xml; charset=utf-8")


def _absender_erlaubt() -> bool:
	liste = [
		x.strip()
		for x in (einstellungen().get("sipgate_absender") or "").replace("\n", ",").split(",")
		if x.strip()
	]
	return not liste or (frappe.local.request_ip or "") in liste


def _geheimnis_passt(angabe: str | None) -> bool:
	soll = geheimnis.lesen("sipgate_geheimnis")
	return bool(soll and angabe) and hmac.compare_digest(soll.encode(), angabe.encode())


def meldung_url() -> str:
	"""Adresse, die bei sipgate als Webhook eingetragen wird (mit Geheimnis)."""
	return f"{get_url()}{PFAD}?geheimnis={quote(geheimnis.lesen('sipgate_geheimnis') or '', safe='')}"


@frappe.whitelist(allow_guest=True, methods=["POST"])
def sipgate_meldung(**_kwargs):
	daten = frappe._dict(frappe.form_dict)  # set_user leert form_dict
	if not dienst_aktiv("sipgate") or not _geheimnis_passt(daten.get("geheimnis")) or not _absender_erlaubt():
		return _xml(status=403)
	ereignis, kennung = daten.get("event"), (daten.get("callId") or "").strip()
	if not kennung or ereignis not in ("newCall", "answer", "hangup"):
		return _xml()
	frappe.set_user("Administrator")
	try:
		if ereignis == "newCall":
			neuer_anruf(kennung, daten.get("direction"), daten.get("from"), daten.get("to"))
			url = meldung_url().replace("&", "&amp;").replace('"', "&quot;")
			return _xml(f'<Response onAnswer="{url}" onHangup="{url}"/>')
		if ereignis == "answer":
			angenommen(kennung)
		else:
			aufgelegt(kennung, daten.get("cause"))
		return _xml()
	finally:
		frappe.set_user("Guest")


def neuer_anruf(kennung: str, richtung: str | None, von: str | None, an: str | None) -> str | None:
	if frappe.db.exists("Call Log", kennung):
		return None  # schon verarbeitet
	doc = frappe.get_doc(
		{
			"doctype": "Call Log",
			"id": kennung,
			"from": (von or "").strip(),
			"to": (an or "").strip(),
			"type": "Outgoing" if richtung == "out" else "Incoming",
			"status": "Ringing",
			"medium": MEDIUM,
		}
	)
	try:
		doc.insert(ignore_permissions=True)
	except frappe.DuplicateEntryError:
		return None
	if doc.type == "Incoming":
		_melden("show_call_popup", doc)
	return doc.name


def angenommen(kennung: str):
	if not frappe.db.exists("Call Log", kennung):
		return
	doc = frappe.get_doc("Call Log", kennung, for_update=True)
	if doc.status != "Ringing":
		return
	doc.status = "In Progress"
	doc.start_time = now_datetime()
	doc.save(ignore_permissions=True)
	if doc.type == "Incoming":
		_melden("show_call_popup", doc)


def aufgelegt(kennung: str, grund: str | None):
	if not frappe.db.exists("Call Log", kennung):
		return
	doc = frappe.get_doc("Call Log", kennung, for_update=True)
	if doc.status in ENDE:
		return
	jetzt = now_datetime()
	if grund == "normalClearing" or not grund:
		doc.status = "Completed" if doc.status == "In Progress" else "No Answer"
	else:
		doc.status = GRUND.get(grund, "Failed")
	doc.end_time = jetzt
	doc.duration = int(time_diff_in_seconds(jetzt, doc.start_time)) if doc.start_time else 0
	doc.save(ignore_permissions=True)
	if doc.type == "Incoming":
		_melden(f"call_{doc.id}_{'ended' if doc.status == 'Completed' else 'missed'}", doc)


def _empfaenger() -> list[str]:
	personen = frappe.get_all(
		"Has Role", filters={"role": ROLLE_ANNAHME, "parenttype": "User"}, pluck="parent"
	)
	return [p for p in set(personen) if p != "Administrator" and frappe.db.get_value("User", p, "enabled")]


def _melden(ereignis: str, doc):
	for person in _empfaenger():
		frappe.publish_realtime(ereignis, doc.as_dict(), user=person, after_commit=True)


# --- Ticket aus einem Anruf -------------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def ticket_aus_anruf(call_log: str) -> str:
	"""Legt aus einem Anruf ein Helpdesk-Ticket an; ein zweiter Klick öffnet dasselbe Ticket."""
	anruf = frappe.get_doc("Call Log", call_log)
	anruf.check_permission("read")
	frappe.has_permission("HD Ticket", "create", throw=True)
	if anruf.get("tc_ticket") and frappe.db.exists("HD Ticket", anruf.tc_ticket):
		return anruf.tc_ticket

	kontakt = next((l.link_name for l in anruf.links if l.link_doctype == "Contact"), None)
	kunde = anruf.customer or next((l.link_name for l in anruf.links if l.link_doctype == "Customer"), None)
	nummer = anruf.get("from") if anruf.type == "Incoming" else anruf.get("to")
	name = (kontakt and frappe.db.get_value("Contact", kontakt, "full_name")) or kunde or nummer
	zeit = anruf.start_time or anruf.creation
	ticket = frappe.get_doc(
		{
			"doctype": "HD Ticket",
			"subject": _("Anruf von {0}").format(name)
			if anruf.type == "Incoming"
			else _("Anruf bei {0}").format(name),
			"description": "<p>{}</p>".format(
				"<br>".join(
					frappe.utils.escape_html(z)
					for z in [
						_("Nummer: {0}").format(nummer or "-"),
						_("Zeit: {0}").format(frappe.utils.format_datetime(zeit, "dd.MM.yyyy HH:mm")),
						_("Dauer: {0} Sekunden").format(int(anruf.duration or 0)),
						_("Notiz: {0}").format(anruf.summary or "-"),
					]
				)
			),
			"ticket_type": TICKETART if frappe.db.exists("HD Ticket Type", TICKETART) else None,
			"contact": kontakt,
			"raised_by": (kontakt and frappe.db.get_value("Contact", kontakt, "email_id")) or None,
			"customer": kunde and frappe.db.get_value("HD Customer", {"erpnext_customer": kunde}, "name"),
		}
	)
	ticket.insert(ignore_permissions=True)
	anruf.tc_ticket = ticket.name
	if not any(l.link_doctype == "HD Ticket" and l.link_name == ticket.name for l in anruf.links):
		anruf.append("links", {"link_doctype": "HD Ticket", "link_name": ticket.name})
	anruf.save(ignore_permissions=True)
	return ticket.name
