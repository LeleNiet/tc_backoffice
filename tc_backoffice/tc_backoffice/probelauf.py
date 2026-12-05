"""BO-23: Bericht zum Monatsprobelauf auf test-office.

Der Probelauf geht einen ganzen Monat mit Testdaten durch: Vertrag, Mandant, UE, Rechnung, Zahlung,
Mahnung, Nur-Lese-Zugang (Ablauf in docs/BETRIEB.md, Abschnitt „Monatsprobelauf“). Dieser Bericht
zählt, was im Monat geschehen ist, und listet alles, was Handarbeit gebraucht hätte. Er liest nur.

„Ohne Handarbeit“ heißt: kein Rechnungslauf in „Ausnahme“, kein Produktauftrag in „Fehler“, kein
Eintrag im Fehlerprotokoll der eigenen App. Freigaben, die der Plan vorsieht (etwa die erste
Rechnung ansehen), zählen nicht als Handarbeit.
"""

import frappe
from frappe import _
from frappe.utils import get_first_day, get_last_day, getdate

ROLLEN = ("TC Geschäftsführung", "System Manager")


def _zeitraum(monat: str):
	von = get_first_day(getdate(f"{monat}-01"))
	return von, get_last_day(von)


@frappe.whitelist()
def bericht(monat: str) -> dict:
	"""Zahlen und Befunde eines Monats (JJJJ-MM)."""
	if not set(ROLLEN) & set(frappe.get_roles()):
		frappe.throw(_("Den Probelauf sieht nur die Geschäftsführung."), frappe.PermissionError)
	von, bis = _zeitraum(monat)
	# „between“ mit Tagen schließt bei Zeitfeldern den ganzen letzten Tag ein
	zeit = ("between", [von, bis])
	im_monat = {"creation": zeit}

	def zahl(doctype, **filter_):
		return frappe.db.count(doctype, filter_)

	zahlen = {
		"vertraege_unterschrieben": zahl("TC Vertrag", status="Unterschrieben", unterschrieben_am=zeit),
		"mandanten_angelegt": zahl("TC Produktauftrag", art="mandant_anlegen", status="Erledigt", erledigt_am=zeit),
		"nutzungsmeldungen": zahl("TC Nutzungsmeldung", monat=monat),
		"rechnungen_gebucht": zahl("Sales Invoice", docstatus=1, is_return=0, posting_date=zeit),
		"gutschriften": zahl("Sales Invoice", docstatus=1, is_return=1, posting_date=zeit),
		"rechnungen_versendet": zahl("TC Rechnungslauf", schritt="Versendet", versendet_am=zeit),
		"zahlungen": zahl("Payment Entry", docstatus=1, payment_type="Receive", posting_date=zeit),
		"mahnungen": zahl("Dunning", docstatus=1, posting_date=zeit),
		"nur_lesen_gesetzt": frappe.db.count("TC Einschraenkung", {"aktion": "Einschränken", **im_monat}),
		"nur_lesen_aufgehoben": frappe.db.count("TC Einschraenkung", {"aktion": "Aufheben", **im_monat}),
	}
	befunde = []
	for name, kunde in frappe.get_all(
		"TC Rechnungslauf", filters={"schritt": "Ausnahme", **im_monat}, fields=["name", "kunde"], as_list=True
	):
		befunde.append(_("Rechnungslauf {0} ({1}) in Ausnahme").format(name, kunde))
	for name, art in frappe.get_all(
		"TC Produktauftrag", filters={"status": "Fehler", **im_monat}, fields=["name", "art"], as_list=True
	):
		befunde.append(_("Produktauftrag {0} ({1}) mit Fehler").format(name, art))
	for name, titel in frappe.get_all(
		"Error Log",
		filters={"method": ("like", "TC %"), **im_monat},
		fields=["name", "method"],
		as_list=True,
		limit=50,
	):
		befunde.append(_("Fehlerprotokoll {0}: {1}").format(name, titel))
	return {
		"monat": monat,
		"umgebung": frappe.conf.get("tc_umgebung") or "produktion",
		"zahlen": zahlen,
		"befunde": befunde,
		"ohne_handarbeit": not befunde,
	}
