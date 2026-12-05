"""Prüfregeln für ausgelesene Belege: Summen, Dublette, Lieferant, Aufwandskonto.

Die Regeln setzen nur Felder und Hinweise am TC Beleg. Sie buchen nichts.
"""

import re
from decimal import Decimal

import frappe
from frappe import _

from tc_backoffice.bank_belege.geld import betrag, gleich

PFLICHTFELDER = ("lieferant_name", "rechnungsnummer", "datum", "netto", "steuer", "brutto")


def normalisiere_iban(iban: str | None) -> str:
	return re.sub(r"\s+", "", iban or "").upper()


def normalisiere_ust_id(ust_id: str | None) -> str:
	return re.sub(r"[\s.\-]", "", ust_id or "").upper()


def summen_pruefen(beleg, toleranz=Decimal("0")) -> list[str]:
	"""Positionen ergeben Netto, Netto plus Steuer ergibt Brutto. Centgenau bis auf die Toleranz."""
	hinweise = []
	netto, steuer, brutto = betrag(beleg.netto), betrag(beleg.steuer), betrag(beleg.brutto)
	if netto is None or steuer is None or brutto is None:
		return [_("Netto, Steuer oder Brutto fehlt.")]
	if beleg.positionen:
		summe = sum((betrag(p.betrag) or Decimal("0")) for p in beleg.positionen)
		if not gleich(summe, netto, toleranz):
			hinweise.append(_("Summe der Positionen {0} weicht vom Netto {1} ab.").format(summe, netto))
		for p in beleg.positionen:
			if p.einzelpreis not in (None, "") and p.menge not in (None, ""):
				soll = betrag(Decimal(repr(float(p.menge))) * (betrag(p.einzelpreis) or Decimal("0")))
				if not gleich(soll, p.betrag, toleranz):
					hinweise.append(
						_("Position „{0}“: Menge mal Einzelpreis ergibt {1}, nicht {2}.").format(
							p.beschreibung, soll, betrag(p.betrag)
						)
					)
	if not gleich(netto + steuer, brutto, toleranz):
		hinweise.append(_("Netto {0} plus Steuer {1} ergibt nicht Brutto {2}.").format(netto, steuer, brutto))
	return hinweise


def lieferant_finden(ust_id: str | None, iban: str | None) -> str | None:
	"""Lieferant über USt-ID (Feld tax_id) oder IBAN eines Bankkontos des Lieferanten."""
	ust = normalisiere_ust_id(ust_id)
	if ust:
		treffer = frappe.db.sql(
			"""select name from `tabSupplier` where disabled = 0
			and upper(replace(replace(replace(ifnull(tax_id, ''), ' ', ''), '.', ''), '-', '')) = %s""",
			ust,
		)
		if len(treffer) == 1:
			return treffer[0][0]
	nummer = normalisiere_iban(iban)
	if nummer:
		treffer = frappe.db.sql(
			"""select distinct party from `tabBank Account` where party_type = 'Supplier'
			and upper(replace(ifnull(iban, ''), ' ', '')) = %s""",
			nummer,
		)
		if len(treffer) == 1:
			return treffer[0][0]
	return None


def dublette_finden(beleg) -> tuple[str | None, str | None]:
	"""Gleiche Rechnungsnummer beim selben Lieferanten: Eingangsrechnung oder anderer Beleg."""
	nummer = (beleg.rechnungsnummer or "").strip()
	if not nummer:
		return None, None
	rechnung = None
	if beleg.supplier:
		rechnung = frappe.db.get_value(
			"Purchase Invoice",
			{
				"supplier": beleg.supplier,
				"bill_no": nummer,
				"docstatus": ["<", 2],
				"tc_beleg": ["!=", beleg.name],
			},
			"name",
		)
	filter_beleg = {"rechnungsnummer": nummer, "name": ["!=", beleg.name or ""]}
	if beleg.supplier:
		filter_beleg["supplier"] = beleg.supplier
	else:
		filter_beleg["lieferant_name"] = beleg.lieferant_name or ""
	anderer = frappe.db.get_value("TC Beleg", filter_beleg, "name")
	return rechnung, anderer


def aufwandskonto_vorschlagen(supplier: str | None, company: str) -> str | None:
	"""Konto der letzten gebuchten Eingangsrechnung des Lieferanten."""
	if not supplier:
		return None
	treffer = frappe.db.sql(
		"""select item.expense_account from `tabPurchase Invoice Item` item
		join `tabPurchase Invoice` pi on pi.name = item.parent
		where pi.supplier = %s and pi.company = %s and pi.docstatus = 1 and ifnull(item.expense_account, '') != ''
		order by pi.posting_date desc, pi.creation desc limit 1""",
		(supplier, company),
	)
	return treffer[0][0] if treffer else None


def pruefen(beleg) -> list[str]:
	"""Führt alle Regeln aus, setzt Felder am Beleg und gibt die Hinweise zurück."""
	from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen

	hinweise = []
	fehlend = [feld for feld in PFLICHTFELDER if beleg.get(feld) in (None, "")]
	if fehlend:
		hinweise.append(_("Es fehlen: {0}.").format(", ".join(fehlend)))

	summen = summen_pruefen(beleg, einstellungen().beleg_toleranz or 0)
	beleg.summen_ok = 0 if summen else 1
	hinweise += summen

	if not beleg.supplier:
		beleg.supplier = lieferant_finden(beleg.ust_id, beleg.iban)
	if not beleg.supplier:
		hinweise.append(_("Lieferant nicht zugeordnet: weder USt-ID noch IBAN passen eindeutig."))

	beleg.dublette, beleg.dublette_beleg = dublette_finden(beleg)
	if beleg.dublette:
		hinweise.append(_("Rechnungsnummer gibt es beim Lieferanten schon: {0}.").format(beleg.dublette))
	if beleg.dublette_beleg:
		hinweise.append(_("Derselbe Beleg liegt schon vor: {0}.").format(beleg.dublette_beleg))

	if not beleg.aufwandskonto:
		beleg.aufwandskonto = (
			aufwandskonto_vorschlagen(beleg.supplier, beleg.company) or einstellungen().beleg_aufwandskonto
		)

	beleg.hinweise = "\n".join(hinweise)
	return hinweise
