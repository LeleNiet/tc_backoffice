"""Nummernkreise im Betrieb (Entscheidung 5.12.2026).

- Rechnungen und Rechnungskorrekturen tragen als Entwurf eine vorläufige Nummer (ENTW-…). Die
  endgültige Nummer RE-JJ-###### bzw. RK-JJ-###### entsteht erst beim Buchen. Ein gelöschter
  Entwurf hinterlässt so keine Lücke in RE und RK (§ 14 Abs. 4 Nr. 4 UStG: fortlaufend, einmalig).
- Externe Serien beginnen jedes Jahr bei einem zufälligen Startwert (100000 bis 500000). Gesetzt
  wird vorab für das laufende und ab Dezember für das nächste Jahr, jeder Wert im Verlauf
  „TC Startwert“ für die Verfahrensdokumentation.
- Kundennummern (Debitoren) werden zufällig aus den freien Nummern 10000 bis 69999 gezogen; der
  Kunde heißt KD-<Nummer>, DATEV und Produkt bekommen nur die Zahl.
"""

import secrets

import frappe
from frappe import _
from frappe.model.naming import make_autoname
from frappe.query_builder import DocType
from frappe.utils import getdate, now_datetime, nowdate

from tc_backoffice.einrichtung.nummernkreise import EINMAL, ENTWURF, JE_JAHR, KORREKTUR, RECHNUNG

START_VON = 100000
START_BIS = 500000
VORLAUF_MONAT = 12  # ab Dezember den Startwert des Folgejahres setzen


# --- Startwerte ---------------------------------------------------------------------------------


def _schluessel(praefix: str, jahr: int | None) -> str:
	"""Schlüssel in tabSeries: RE-27- für RE-.YY.-.######, VTR- für VTR-{######}."""
	return f"{praefix}{jahr % 100:02d}-" if jahr else praefix


def startwert_setzen(schluessel: str, jahr: int | None) -> int | None:
	"""Setzt einen zufälligen Startwert, solange die Serie noch nicht benutzt wurde. Gibt ihn zurück."""
	serie = DocType("Series")
	vorhanden = frappe.qb.from_(serie).select(serie.current).where(serie.name == schluessel).run()
	if vorhanden:
		return None
	start = START_VON + secrets.randbelow(START_BIS - START_VON + 1)
	# current ist die zuletzt vergebene Zahl; die erste Nummer ist also der Startwert selbst
	frappe.qb.into(serie).insert(schluessel, start - 1).run()
	frappe.get_doc(
		{
			"doctype": "TC Startwert",
			"serie": schluessel,
			"jahr": jahr or 0,
			"startwert": start,
			"gesetzt_am": now_datetime(),
		}
	).insert(ignore_permissions=True)
	return start


def startwerte_setzen(heute=None) -> dict:
	"""Täglich: Startwerte des laufenden Jahres, ab Dezember auch des nächsten. Wiederholbar."""
	tag = getdate(heute or nowdate())
	jahre = [tag.year] + ([tag.year + 1] if tag.month >= VORLAUF_MONAT else [])
	gesetzt = {}
	for jahr in jahre:
		for praefix in JE_JAHR:
			start = startwert_setzen(_schluessel(praefix, jahr), jahr)
			if start:
				gesetzt[_schluessel(praefix, jahr)] = start
	for praefix in EINMAL:
		start = startwert_setzen(praefix, None)
		if start:
			gesetzt[praefix] = start
	return gesetzt


# --- Rechnungen: vorläufig als Entwurf, endgültig beim Buchen ------------------------------------


def ist_vorlaeufig(name: str | None) -> bool:
	return bool(name) and name.startswith(ENTWURF.split(".")[0])


def rechnung_vor_anlage(doc, method=None):
	"""Sales Invoice before_insert: Neue Rechnungen und Korrekturen bekommen die vorläufige Serie.
	Eine Korrektur aus make_sales_return übernähme sonst die Serie der Rechnung."""
	if not doc.get("amended_from"):
		doc.naming_series = ENTWURF


def endgueltige_nummer(doc, method=None):
	"""Sales Invoice before_submit: vorläufige Nummer durch RE-/RK-Nummer ersetzen.

	Umbenannt wird mit frappe.rename_doc vor dem Anlegen der Buchungen (on_submit): Positionen,
	Zahlungsplan, Anhänge, Verläufe und alle Verweise folgen der neuen Nummer."""
	if not ist_vorlaeufig(doc.name):
		return
	reihe = KORREKTUR if doc.is_return else RECHNUNG
	alt = doc.name
	neu = make_autoname(reihe, doc=doc)
	frappe.rename_doc(doc.doctype, alt, neu, force=True, show_alert=False)
	# naming_series ist nach dem Anlegen fest: in der Datenbank mitziehen, sonst lehnt submit ab
	serie = reihe.rsplit(".", 1)[0]
	frappe.db.set_value(doc.doctype, neu, "naming_series", serie, update_modified=False)
	doc.name = neu
	doc.naming_series = serie
	for zeile in doc.get_all_children():
		zeile.parent = neu
	# Vergleichsstand für „nur einmal setzbare“ Felder unter der neuen Nummer neu laden
	doc.load_doc_before_save()
	doc.add_comment("Info", _("Endgültige Nummer {0} beim Buchen vergeben (Entwurf {1}).").format(neu, alt))


# --- Kundennummer -------------------------------------------------------------------------------


def zufaellige_kundennummer(company: str) -> int:
	"""Freie Debitorennummer zufällig aus [Erste Debitorennummer, 69999]."""
	from tc_backoffice.einrichtung.debitoren import DEBITOR_ENDE

	start = frappe.db.get_single_value("TC Einstellungen", "debitor_start") or 10000
	vergeben = {
		int(n)
		for (n,) in frappe.db.sql(
			"""select debtor_creditor_number from `tabParty Account`
			where parenttype = 'Customer' and ifnull(debtor_creditor_number, '') != '' for update"""
		)
		if str(n).isdigit()
	} | {
		int(n)
		for n in frappe.get_all("Customer", filters={"tc_kundennummer": ("is", "set")}, pluck="tc_kundennummer")
		if str(n).isdigit()
	}
	frei = DEBITOR_ENDE - start + 1 - len([n for n in vergeben if start <= n <= DEBITOR_ENDE])
	if frei <= 0:
		frappe.throw(_("Der Bereich der Debitorennummern ist erschöpft."))
	while True:
		nummer = start + secrets.randbelow(DEBITOR_ENDE - start + 1)
		if nummer not in vergeben:
			return nummer


def kunde_vor_anlage(doc, method=None):
	"""Customer before_insert (vor der Benennung): Kundennummer festlegen und als Debitorennummer der
	eigenen Firma eintragen. Eine schon gesetzte Nummer (Bestandsträger) bleibt."""
	from tc_backoffice.einrichtung.grunddaten import firma

	company = firma()
	zeile = next((z for z in doc.get("accounts") or [] if z.company == company), None)
	nummer = doc.get("tc_kundennummer") or (zeile.debtor_creditor_number if zeile else None)
	if not nummer:
		nummer = str(zufaellige_kundennummer(company))
	doc.tc_kundennummer = str(nummer)
	if company and frappe.db.exists("Company", company):
		if not zeile:
			zeile = doc.append(
				"accounts",
				{"company": company, "account": frappe.get_cached_value("Company", company, "default_receivable_account")},
			)
		zeile.debtor_creditor_number = str(nummer)
