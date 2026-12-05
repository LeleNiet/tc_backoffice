"""Glocke wie in der Plattform (`GET /plattform/hinweise`), über die Glocke von Frappe (Notification Log).

Zwei Arten wie dort:
- „Hinweise“: Bestätigung angefragt (Notfallweg und die anderen Handlungen mit zwei Personen) an die angefragte
  Person; ungelesen, bis entschieden ist. Ziel: die Trägerakte.
- „Neu im System“: eingetragene Aktualisierung an alle, die App Control lesen; ohne Punkt an der Glocke (in der
  Plattform nicht „neu“). Ziel: „Geplante Aktualisierung“.
Außer dem Namen des Trägers keine Angaben eines Trägers, nie Personen eines Trägers.
"""

import frappe
from frappe import _
from frappe.utils import format_datetime

LESEN = ("System Manager", "TC Technik", "TC Onboarding Support", "TC Geschäftsführung")


def _log(fuer: str, titel: str, text: str, link: str, doctype: str, name: str, gelesen: bool) -> None:
	frappe.get_doc({
		"doctype": "Notification Log", "for_user": fuer, "type": "Alert", "subject": titel, "email_content": text,
		"link": link, "document_type": doctype, "document_name": name, "read": 1 if gelesen else 0,
	}).insert(ignore_permissions=True)


def bestaetigung_angefragt(kundennummer: str, traeger: str, art: str, zweite_person: str, antrag_id: str) -> None:
	von = frappe.utils.get_fullname(frappe.session.user)
	_log(zweite_person, _("{0}: Bestätigung von {1} für „{2}“ angefragt").format(art, von, traeger),
	     _("In der Trägerakte prüfen und bestätigen."), f"/app/tc-traeger/{kundennummer}", "TC Mandantenstatus", kundennummer, False)
	frappe.cache.hset("tc_glocke_antrag", antrag_id, zweite_person)


def antrag_erledigt(kundennummer: str, antrag_id: str) -> None:
	"""Nach Bestätigen, Ablehnen oder Abbrechen: der Hinweis ist nicht mehr offen (in der Plattform verschwindet er)."""
	person = frappe.cache.hget("tc_glocke_antrag", antrag_id)
	filter_ = {"document_type": "TC Mandantenstatus", "document_name": kundennummer, "read": 0,
	           "link": f"/app/tc-traeger/{kundennummer}"}
	if person:
		filter_["for_user"] = person
	for name in frappe.get_all("Notification Log", filters=filter_, pluck="name"):
		frappe.db.set_value("Notification Log", name, "read", 1, update_modified=False)
	frappe.cache.hdel("tc_glocke_antrag", antrag_id)


def _leser() -> list[str]:
	return frappe.get_all(
		"Has Role", filters={"role": ["in", LESEN], "parenttype": "User", "parent": ["not in", ("Administrator", "Guest")]},
		pluck="parent", distinct=True,
	)


def aktualisierung_angekuendigt(name: str) -> None:
	"""Eingetragene Aktualisierung (TC Aktualisierung) einmal je Person in die Glocke."""
	doc = frappe.get_doc("TC Aktualisierung", name)
	stand = _("Aktualisierung angekündigt")
	text = _("{0}: Beginn am {1} Uhr.").format(stand, format_datetime(doc.beginn, "dd.MM.yyyy, HH:mm"))
	schon = set(frappe.get_all("Notification Log", filters={"document_type": "TC Aktualisierung", "document_name": name}, pluck="for_user"))
	for person in _leser():
		if person in schon or not frappe.db.get_value("User", person, "enabled"):
			continue
		_log(person, _("Geplante Aktualisierung"), text, f"/app/tc-aktualisierung/{name}", "TC Aktualisierung", name, True)


def aktualisierung_abgesagt(name: str) -> None:
	for log in frappe.get_all("Notification Log", filters={"document_type": "TC Aktualisierung", "document_name": name}, pluck="name"):
		frappe.delete_doc("Notification Log", log, ignore_permissions=True, force=True)
