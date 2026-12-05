"""Kennzahlen oben auf der Startseite von App Control (Wunsch Nutzer 5.12.2026: „nochmal überdenken“).

Vier Fragen, die sich die Gründer jeden Tag stellen: Wie viele Träger arbeiten mit uns und in welchem Paket?
Was haben wir diesen Monat berechnet? Wie viel Geld ist offen, und wie viel davon ist überfällig?
Was muss heute jemand erledigen? Jede Kachel führt zur passenden Liste. Werte nur für Konten,
die den zugrunde liegenden DocType lesen dürfen; Geld in Euro, Cent-genau aus gebuchten Rechnungen.
"""

import frappe
from frappe.query_builder.functions import Coalesce, Sum
from pypika.terms import Case
from frappe.utils import add_months, flt, fmt_money, get_first_day, getdate, today

PAKETE = (("basic", "Basic"), ("premium", "Premium"), ("ultra", "Ultra"))


def _darf(doctype: str) -> bool:
	return bool(frappe.has_permission(doctype, "read"))


def _geld(betrag: float) -> str:
	return fmt_money(betrag, precision=2, currency="EUR")


def traeger() -> dict:
	je_paket = {}
	for paket in frappe.get_all("TC Mandantenstatus", filters={"zustand": "aktiv"}, pluck="paket"):
		je_paket[paket] = je_paket.get(paket, 0) + 1
	return {"aktiv": sum(je_paket.values()), "je_paket": {k: je_paket.get(k, 0) for k, _n in PAKETE}}


def umsatz(stichtag=None) -> dict:
	"""Nettobetrag der gebuchten Ausgangsrechnungen (Gutschriften abgezogen) im laufenden und im Vormonat."""
	tag = getdate(stichtag or today())
	beginn = get_first_day(tag)
	vormonat = add_months(beginn, -1)
	si = frappe.qb.DocType("Sales Invoice")

	def summe(von, bis):
		zeile = (
			frappe.qb.from_(si)
			.select(Coalesce(Sum(si.base_net_total), 0))
			.where((si.docstatus == 1) & (si.posting_date >= von) & (si.posting_date < bis))
		).run()
		return flt(zeile[0][0], 2)

	return {"monat": summe(beginn, add_months(beginn, 1)), "vormonat": summe(vormonat, beginn)}


def offen(stichtag=None) -> dict:
	tag = getdate(stichtag or today())
	si = frappe.qb.DocType("Sales Invoice")
	zeile = (
		frappe.qb.from_(si)
		.select(
			Coalesce(Sum(si.outstanding_amount), 0),
			Coalesce(Sum(Case().when(si.due_date < tag, si.outstanding_amount).else_(0)), 0),
		)
		.where((si.docstatus == 1) & (si.outstanding_amount > 0))
	).run()[0]
	return {"offen": flt(zeile[0], 2), "ueberfaellig": flt(zeile[1], 2)}


def aufgaben() -> dict:
	werte = {}
	if _darf("TC Beleg"):
		werte["belege"] = frappe.db.count("TC Beleg", {"status": ["in", ["Neu", "Ausgelesen", "Prüfung offen"]]})
	if _darf("TC Produktauftrag"):
		werte["auftraege"] = frappe.db.count("TC Produktauftrag", {"status": "Fehler"})
	if _darf("TC Einschraenkungsvorschlag"):
		werte["vorschlaege"] = frappe.db.count("TC Einschraenkungsvorschlag", {"status": "Offen"})
	return werte


@frappe.whitelist()
def werte() -> list[dict]:
	"""Kacheln für die Startseite; jede nur, wenn das Konto die Daten lesen darf."""
	kacheln = []
	if _darf("TC Mandantenstatus"):
		t = traeger()
		kacheln.append({
			"titel": "Aktive Träger",
			"wert": str(t["aktiv"]),
			"unter": " · ".join(f"{name} {t['je_paket'][k]}" for k, name in PAKETE),
			"liste": "TC Mandantenstatus", "filter": {"zustand": "aktiv"},
			"ton": "blau",
		})
	if _darf("Sales Invoice"):
		u = umsatz()
		kacheln.append({
			"titel": "Umsatz im Monat",
			"wert": _geld(u["monat"]),
			"unter": f"Vormonat {_geld(u['vormonat'])} (netto)",
			"liste": "Sales Invoice", "filter": {"docstatus": 1},
			"ton": "gruen",
		})
		o = offen()
		kacheln.append({
			"titel": "Offene Beträge",
			"wert": _geld(o["offen"]),
			"unter": f"davon überfällig {_geld(o['ueberfaellig'])}",
			"liste": "Sales Invoice", "filter": {"docstatus": 1, "outstanding_amount": [">", 0]},
			"ton": "rot" if o["ueberfaellig"] else "orange",
		})
	a = aufgaben()
	if a:
		teile = []
		if "belege" in a:
			teile.append(f"{a['belege']} Belege")
		if "auftraege" in a:
			teile.append(f"{a['auftraege']} Fehler")
		if "vorschlaege" in a:
			teile.append(f"{a['vorschlaege']} Vorschläge")
		ziel = (
			("TC Produktauftrag", {"status": "Fehler"}) if a.get("auftraege")
			else ("TC Einschraenkungsvorschlag", {"status": "Offen"}) if a.get("vorschlaege")
			else ("TC Beleg", {"status": ["in", ["Neu", "Ausgelesen", "Prüfung offen"]]})
		)
		kacheln.append({
			"titel": "Zu erledigen",
			"wert": str(sum(a.values())),
			"unter": " · ".join(teile),
			"liste": ziel[0], "filter": ziel[1],
			"ton": "violett",
		})
	return kacheln
