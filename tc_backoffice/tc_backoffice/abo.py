"""BO-07: Abo-Modul fest eingestellt (Plan, Abschnitt „Abo in ERPNext“ und „7. Kündigung“).

ERPNext rechnet das Abo; diese App setzt sechs feste Einstellungen durch, führt Paket, Laufzeit und
Vertragsbeginn als eigene Felder, rechnet die Grundgebühr bei Beginn oder Ende im Monat anteilig und
kündigt. Alles über Hooks und öffentliche Methoden des Abos, kein Eingriff in den Code von ERPNext.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _
from frappe.utils import add_days, add_months, date_diff, get_first_day, get_last_day, getdate, nowdate

GRUNDGEBUEHR_ARTIKEL = "GRUNDGEBUEHR"
PLATZHALTER_ARTIKEL = "PLATZHALTER"
DATENUEBERNAHME_ARTIKEL = "DATENUEBERNAHME"
PLAN_GRUNDGEBUEHR = "Grundgebühr"
PLAN_PLATZHALTER = "Platzhalter 0 €"
HAUPT = "Haupt-Abo"
NEBEN = "Neben-Abo"
MONAT = "Monat"
JAHR = "Jahr"
KUENDIGUNGSFRIST_MONATE = 1
PAKETE = ("Basic", "Premium", "Ultra")

# Die sechs festen Einstellungen am Abo (die anteilige Berechnung steht global in Subscription Settings)
FEST = {
	"generate_new_invoices_past_due_date": 1,  # neue Rechnung trotz offener Rechnung
	"submit_invoice": 0,  # nicht automatisch buchen
	"apply_additional_discount": "Net Total",  # Rabatt auf den Nettobetrag
	"follow_calendar_months": 0,  # Kalendermonate über den Beginn am Monatsersten, nicht über diese Option
	"cancel_at_period_end": 0,  # Kündigung nur über die eigene App
	"generate_invoice_at": "End of the current subscription period",
}
FEST_GLOBAL = {"prorate": 0, "cancel_after_grace": 0}

# Felder, die ein Neben-Abo vom Haupt-Abo übernimmt
VOM_HAUPT_ABO = ("tc_paket", "tc_laufzeit", "tc_laufzeitbeginn", "tc_laufzeitende", "tc_nachlass")


# ---------------------------------------------------------------- Rechnen (ohne Datenbank)


def cent(betrag) -> Decimal:
	"""Kaufmännisch auf den Cent gerundet."""
	return Decimal(str(betrag)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def anteilige_grundgebuehr(betrag, von, bis, beginn=None, ende=None) -> Decimal:
	"""Grundgebühr eines Abrechnungszeitraums (innerhalb eines Kalendermonats) nach Vertragstagen.

	Vertragstage im Zeitraum geteilt durch die Tage des Monats, auf den Cent gerundet (Leo, 4.12.2026).
	"""
	von, bis = getdate(von), getdate(bis)
	erster, letzter = getdate(get_first_day(von)), getdate(get_last_day(von))
	if bis > letzter:
		frappe.throw(_("Ein Abrechnungszeitraum muss in einem Kalendermonat liegen."))
	start = max(erster, getdate(beginn)) if beginn else erster
	schluss = min(letzter, getdate(ende)) if ende else letzter
	tage = date_diff(schluss, start) + 1
	monatstage = date_diff(letzter, erster) + 1
	if tage <= 0:
		return Decimal("0.00")
	if tage == monatstage:
		return cent(betrag)
	return cent(Decimal(str(betrag)) * tage / monatstage)


def monatserster(tag) -> date:
	return getdate(get_first_day(getdate(tag)))


def naechster_monatserster(tag) -> date:
	tag = getdate(tag)
	return tag if tag.day == 1 else getdate(add_months(get_first_day(tag), 1))


def laufzeitende(beginn, monate: int) -> date:
	return getdate(add_days(add_months(getdate(beginn), monate), -1))


def fruehestes_ende(eingang) -> date:
	"""Monatsvertrag: mindestens ein Monat Frist, wirksam zur Monatsmitte oder zum Monatsende.

	Eingang 10.3. → 15.4.; 15.3. → 15.4.; 20.3. → 30.4. (Plan, Paketwechsel und 7. Kündigung).
	"""
	frist = getdate(add_months(getdate(eingang), KUENDIGUNGSFRIST_MONATE))
	if frist.day <= 15:
		return frist.replace(day=15)
	return getdate(get_last_day(frist))


def ist_stichtag(tag) -> bool:
	tag = getdate(tag)
	return tag.day == 15 or tag == getdate(get_last_day(tag))


# ---------------------------------------------------------------- Einstellungen


def _einstellungen():
	return frappe.get_cached_doc("TC Einstellungen")


def nachlass_satz() -> float:
	return float(_einstellungen().jahresvertrag_nachlass or 0)


def laufzeit_monate() -> int:
	return int(_einstellungen().jahresvertrag_monate or 12)


def verlaengerung_monate() -> int:
	wert = _einstellungen().get("jahresvertrag_verlaengerung")
	return 12 if wert is None else int(wert)


# ---------------------------------------------------------------- Hooks am Abo


def vor_anlage(doc, method=None):
	"""Nach dem Standard (before_insert): Beginn auf den Monatsersten legen und den Zeitraum neu setzen."""
	_vorbelegen(doc)
	doc.update_subscription_period(doc.start_date)


def vor_pruefung(doc, method=None):
	"""before_validate: feste Einstellungen setzen, bevor ERPNext prüft."""
	if doc.is_new():
		_vorbelegen(doc)
	for feld, wert in FEST.items():
		doc.set(feld, wert)
	if not doc.apply_additional_discount:
		doc.apply_additional_discount = "Net Total"


def pruefen(doc, method=None):
	"""validate: Kündigung nur über die App, Haupt- und Neben-Abo, Laufzeit."""
	_kuendigung_nur_ueber_app(doc)
	_art_pruefen(doc)
	_laufzeit(doc)


def nach_speichern(doc, method=None):
	"""on_update: Paket und Laufzeit des Haupt-Abos an seine Neben-Abos weitergeben."""
	if doc.get("tc_abo_art") != HAUPT:
		return
	werte = {feld: doc.get(feld) for feld in VOM_HAUPT_ABO}
	for name in frappe.get_all("Subscription", filters={"tc_haupt_abo": doc.name, "tc_abo_art": NEBEN}, pluck="name"):
		frappe.db.set_value("Subscription", name, werte, update_modified=False)


def _vorbelegen(doc):
	if not doc.get("tc_abo_art"):
		doc.tc_abo_art = HAUPT
	if not doc.get("tc_vertragsbeginn"):
		doc.tc_vertragsbeginn = getdate(doc.start_date or nowdate())
	doc.start_date = monatserster(doc.tc_vertragsbeginn)
	if doc.get("tc_abo_art") == NEBEN:
		_vom_haupt_abo(doc)


def _kuendigung_nur_ueber_app(doc):
	if frappe.flags.get("tc_kuendigung"):
		return
	if doc.is_new():
		if doc.end_date or doc.status == "Cancelled" or doc.cancelation_date:
			frappe.throw(_("Ein neues Abo hat kein Enddatum. Gekündigt wird über „Kündigen“."))
		return
	vorher = doc.get_doc_before_save()
	if not vorher:
		return
	for feld in ("end_date", "cancelation_date", "tc_kuendigung_zum", "tc_kuendigung_eingang"):
		if str(doc.get(feld) or "") != str(vorher.get(feld) or ""):
			frappe.throw(_("Kündigung und Enddatum setzt nur „Kündigen“ der eigenen App."))
	if (doc.status == "Cancelled") != (vorher.status == "Cancelled"):
		frappe.throw(_("Kündigung und Enddatum setzt nur „Kündigen“ der eigenen App."))


def _art_pruefen(doc):
	artikel = [frappe.db.get_value("Subscription Plan", p.plan, "item") for p in doc.plans]
	grund = [a for a in artikel if a == GRUNDGEBUEHR_ARTIKEL]
	if doc.tc_abo_art == HAUPT:
		if len(grund) != 1 or any(p.qty != 1 for p in doc.plans if frappe.db.get_value("Subscription Plan", p.plan, "item") == GRUNDGEBUEHR_ARTIKEL):
			frappe.throw(_("Das Haupt-Abo trägt genau einen Plan mit der Grundgebühr, Menge 1."))
		if doc.get("tc_haupt_abo"):
			doc.tc_haupt_abo = None
		andere = frappe.get_all(
			"Subscription",
			filters={"party_type": doc.party_type, "party": doc.party, "tc_abo_art": HAUPT, "status": ("!=", "Cancelled"), "name": ("!=", doc.name)},
			pluck="name",
		)
		if andere and doc.status != "Cancelled":
			frappe.throw(_("{0} hat schon ein Haupt-Abo: {1}").format(doc.party, andere[0]))
	else:
		if grund:
			frappe.throw(_("Ein Neben-Abo hat keine Grundgebühr; sie steht nur am Haupt-Abo."))
		if not doc.get("tc_haupt_abo"):
			frappe.throw(_("Ein Neben-Abo braucht sein Haupt-Abo."))
		if frappe.db.get_value("Subscription", doc.tc_haupt_abo, "tc_abo_art") != HAUPT:
			frappe.throw(_("{0} ist kein Haupt-Abo.").format(doc.tc_haupt_abo))
		_vom_haupt_abo(doc)


def _vom_haupt_abo(doc):
	if not doc.get("tc_haupt_abo"):
		return
	werte = frappe.db.get_value("Subscription", doc.tc_haupt_abo, VOM_HAUPT_ABO, as_dict=True) or {}
	for feld in VOM_HAUPT_ABO:
		doc.set(feld, werte.get(feld))


def _laufzeit(doc):
	"""Laufzeit „Jahr“: Beginn, Ende und Nachlasssatz werden einmal bei Vertragsschluss festgehalten."""
	if doc.tc_abo_art == NEBEN:
		return
	vorher = None if doc.is_new() else doc.get_doc_before_save()
	alt = vorher.get("tc_laufzeit") if vorher else None
	if not doc.tc_laufzeit:
		doc.tc_laufzeit = MONAT
	if doc.tc_laufzeit == JAHR and alt != JAHR:
		# Neuer Vertrag: ab Vertragsbeginn, sonst ab dem folgenden Monatsersten (Vorschlag)
		bezug = doc.tc_vertragsbeginn if doc.is_new() else add_days(nowdate(), 1)
		doc.tc_laufzeitbeginn = naechster_monatserster(bezug)
		doc.tc_laufzeitende = laufzeitende(doc.tc_laufzeitbeginn, laufzeit_monate())
		doc.tc_nachlass = nachlass_satz()
	elif doc.tc_laufzeit == MONAT and alt == JAHR:
		if vorher.tc_laufzeitende and getdate(nowdate()) <= getdate(vorher.tc_laufzeitende):
			frappe.throw(
				_("Der Jahresvertrag läuft bis {0}. Ein Wechsel in den Monatsvertrag gilt erst danach: „Nicht verlängern“ setzen.").format(
					frappe.format(vorher.tc_laufzeitende, "Date")
				)
			)
		doc.tc_laufzeitbeginn = doc.tc_laufzeitende = None
		doc.tc_nachlass = 0
	elif vorher and doc.tc_laufzeit == JAHR:
		# Satz und Laufzeit eines laufenden Vertrags ändern sich nie
		for feld in ("tc_laufzeitbeginn", "tc_laufzeitende", "tc_nachlass"):
			doc.set(feld, vorher.get(feld))
	if doc.tc_laufzeit == MONAT:
		doc.tc_nicht_verlaengern = 0


def nachlass_am(abo: str, tag) -> float:
	"""Nachlass in Prozent auf die UE eines Tages (für den Monatslauf); 0 außerhalb der Laufzeit."""
	werte = frappe.db.get_value("Subscription", abo, ("tc_laufzeit", "tc_laufzeitbeginn", "tc_laufzeitende", "tc_nachlass"), as_dict=True)
	if not werte or werte.tc_laufzeit != JAHR or not werte.tc_laufzeitbeginn:
		return 0.0
	if getdate(werte.tc_laufzeitbeginn) <= getdate(tag) <= getdate(werte.tc_laufzeitende):
		return float(werte.tc_nachlass or 0)
	return 0.0


# ---------------------------------------------------------------- Globale Einstellung


def abo_einstellungen_pruefen(doc, method=None):
	"""Subscription Settings: anteilige Berechnung und Kündigung nach Zahlungsverzug bleiben aus."""
	for feld, wert in FEST_GLOBAL.items():
		doc.set(feld, wert)


# ---------------------------------------------------------------- Rechnung


def rechnung_vor_anlage(doc, method=None):
	"""Sales Invoice before_insert: Grundgebühr bei Beginn oder Ende im Monat anteilig."""
	if not doc.get("subscription") or not doc.from_date or not doc.to_date:
		return
	abo = frappe.db.get_value("Subscription", doc.subscription, ("tc_vertragsbeginn", "tc_kuendigung_zum"), as_dict=True)
	if not abo:
		return
	for zeile in doc.items:
		if zeile.item_code != GRUNDGEBUEHR_ARTIKEL:
			continue
		voll = zeile.rate or 0
		zeile.rate = float(anteilige_grundgebuehr(voll, doc.from_date, doc.to_date, abo.tc_vertragsbeginn, abo.tc_kuendigung_zum))
		if zeile.rate != voll:
			zeile.price_list_rate = zeile.rate
			zeile.discount_percentage = zeile.discount_amount = 0


def rechnung_vor_pruefung(doc, method=None):
	"""Sales Invoice before_validate: Platzhalterzeilen über 0 € entfernen, sobald andere Zeilen da sind."""
	platzhalter = [z for z in doc.items if z.item_code == PLATZHALTER_ARTIKEL and not z.rate]
	if platzhalter and len(platzhalter) < len(doc.items):
		for z in platzhalter:
			doc.remove(z)
		for i, z in enumerate(doc.items, 1):
			z.idx = i


def rechnung_vor_buchung(doc, method=None):
	if any(z.item_code == PLATZHALTER_ARTIKEL for z in doc.items):
		frappe.throw(_("Die Rechnung enthält nur den Platzhalter über 0 € und wird nicht gebucht."))


# ---------------------------------------------------------------- Anlegen


def abo_anlegen(kunde: str, paket: str, laufzeit: str = MONAT, startdatum=None) -> str:
	"""Haupt-Abo eines Kunden anlegen (für „Gewonnen“ im CRM). Wiederholbar: ein vorhandenes
	Haupt-Abo, das nicht gekündigt ist, wird zurückgegeben und nicht verändert."""
	vorhanden = frappe.db.get_value(
		"Subscription", {"party_type": "Customer", "party": kunde, "tc_abo_art": HAUPT, "status": ("!=", "Cancelled")}
	)
	if vorhanden:
		return vorhanden
	pakete = {p.lower(): p for p in PAKETE}
	if (paket or "").lower() not in pakete:
		frappe.throw(_("Unbekanntes Paket: {0}").format(paket))
	laufzeit = (laufzeit or MONAT).capitalize()
	if laufzeit not in (MONAT, JAHR):
		frappe.throw(_("Unbekannte Laufzeit: {0}").format(laufzeit))
	doc = frappe.get_doc(
		{
			"doctype": "Subscription",
			"party_type": "Customer",
			"party": kunde,
			"company": _firma(),
			"tc_abo_art": HAUPT,
			"tc_paket": pakete[paket.lower()],
			"tc_laufzeit": laufzeit,
			"tc_vertragsbeginn": getdate(startdatum or nowdate()),
			"sales_tax_template": _steuervorlage(),
			"days_until_due": 14,
			"plans": [{"plan": PLAN_GRUNDGEBUEHR, "qty": 1}],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def datenuebernahme_berechnen(kunde: str) -> str:
	"""Eigene Rechnung über die Datenübernahme mit Vertragsschluss: einmal, in voller Höhe, ohne Nachlass,
	nicht im Monatslauf (Plan, Preise). Sie entsteht als Entwurf, die Buchhaltung prüft und bucht.
	Wiederholbar: Gibt es für den Kunden schon eine solche Rechnung, wird sie zurückgegeben."""
	from tc_backoffice.abrechnung import listenpreis
	from tc_backoffice.einrichtung.grunddaten import PREISLISTE

	si, zeile = frappe.qb.DocType("Sales Invoice"), frappe.qb.DocType("Sales Invoice Item")
	vorhanden = (
		frappe.qb.from_(si)
		.join(zeile)
		.on(zeile.parent == si.name)
		.select(si.name)
		.where((si.customer == kunde) & (si.docstatus < 2) & (si.is_return == 0) & (zeile.item_code == DATENUEBERNAHME_ARTIKEL))
		.limit(1)
		.run()
	)
	if vorhanden:
		return vorhanden[0][0]
	doc = frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"customer": kunde,
			"company": _firma(),
			"posting_date": nowdate(),
			"currency": "EUR",
			"selling_price_list": PREISLISTE,
			"taxes_and_charges": _steuervorlage(),
			"items": [{"item_code": DATENUEBERNAHME_ARTIKEL, "qty": 1, "rate": float(listenpreis(DATENUEBERNAHME_ARTIKEL, PREISLISTE))}],
		}
	)
	doc.flags.ignore_permissions = True
	doc.set_missing_values()
	doc.insert()
	return doc.name


def _firma() -> str:
	from tc_backoffice.einrichtung.grunddaten import firma

	return firma()


def _steuervorlage() -> str | None:
	from tc_backoffice.einrichtung.grunddaten import STEUERVORLAGE

	return frappe.db.get_value("Sales Taxes and Charges Template", {"title": STEUERVORLAGE, "company": _firma()})


# ---------------------------------------------------------------- Kündigung


@frappe.whitelist()
def kuendigen(abo: str, eingang: str | None = None, zum: str | None = None) -> dict:
	"""Kündigung über die eigene App: setzt Enddatum und Ende des letzten Abrechnungszeitraums.

	Monatsvertrag: Frist ein Monat, zur Monatsmitte oder zum Monatsende. Jahresvertrag: zum
	Laufzeitende. Ein Haupt-Abo nimmt seine Neben-Abos mit.
	"""
	doc = frappe.get_doc("Subscription", abo)
	doc.check_permission("write")
	ergebnis = _kuendigen(doc, getdate(eingang or nowdate()), getdate(zum) if zum else None)
	if doc.tc_abo_art == HAUPT:
		for name in frappe.get_all(
			"Subscription", filters={"tc_haupt_abo": doc.name, "tc_abo_art": NEBEN, "status": ("!=", "Cancelled"), "tc_kuendigung_zum": ("is", "not set")}, pluck="name"
		):
			neben = frappe.get_doc("Subscription", name)
			_kuendigen(neben, getdate(eingang or nowdate()), getdate(ergebnis["zum"]), frist_pruefen=False)
	return ergebnis


def _kuendigen(doc, eingang: date, zum: date | None, frist_pruefen: bool = True) -> dict:
	if doc.status == "Cancelled" or doc.get("tc_kuendigung_zum"):
		frappe.throw(_("Das Abo {0} ist bereits gekündigt.").format(doc.name))
	frueh = fruehestes_ende(eingang)
	if doc.tc_laufzeit == JAHR and doc.tc_laufzeitende:
		# nur zum Laufzeitende; ist die Frist dafür verstrichen, zum folgenden (Vorschlag)
		ende = getdate(doc.tc_laufzeitende)
		while frist_pruefen and ende < getdate(add_months(eingang, KUENDIGUNGSFRIST_MONATE)):
			ende = laufzeitende(add_days(ende, 1), verlaengerung_monate() or laufzeit_monate())
		if zum and frist_pruefen and zum != ende:
			frappe.throw(_("Im Jahresvertrag wirkt die Kündigung nur zum Laufzeitende ({0}).").format(frappe.format(ende, "Date")))
		zum = zum or ende
	else:
		zum = zum or frueh
		if frist_pruefen and (not ist_stichtag(zum) or zum < frueh):
			frappe.throw(
				_("Kündigung frühestens zum {0}, wirksam zum 15. oder zum Monatsende.").format(frappe.format(frueh, "Date"))
			)
	if zum < getdate(doc.tc_vertragsbeginn):
		frappe.throw(_("Das Vertragsende liegt vor dem Vertragsbeginn."))
	if zum < getdate(doc.current_invoice_start):
		frappe.throw(_("Der Zeitraum bis {0} ist schon abgerechnet; das Vertragsende muss danach liegen.").format(doc.current_invoice_start))

	werte = {"tc_kuendigung_zum": zum, "tc_kuendigung_eingang": eingang}
	if getdate(doc.current_invoice_start) <= zum <= getdate(doc.current_invoice_end):
		werte["current_invoice_end"] = zum
	# ERPNext verlangt ein Enddatum nach dem ersten Abrechnungsmonat (validate_end_date).
	erster_monat_ende = getdate(add_days(add_months(doc.start_date, 1), -1))
	frappe.flags.tc_kuendigung = True
	try:
		if zum > erster_monat_ende:
			# Normalfall: ERPNext erzeugt die Schlussrechnung zum Ende des Zeitraums.
			werte["end_date"] = zum
			doc.db_set(werte)
		else:
			# Ende im ersten Monat: Schlussrechnung sofort als Entwurf, Abo danach beendet.
			doc.db_set(werte)
			doc.generate_invoice(from_date=doc.current_invoice_start, to_date=zum)
			doc.db_set({"status": "Cancelled", "cancelation_date": zum})
	finally:
		frappe.flags.tc_kuendigung = False
	doc.add_comment("Info", _("Gekündigt zum {0} (Eingang {1}).").format(frappe.format(zum, "Date"), frappe.format(eingang, "Date")))
	return {"abo": doc.name, "zum": str(zum)}


# ---------------------------------------------------------------- Täglich


def jahresvertraege_verlaengern():
	"""Täglich: abgelaufene Jahresverträge ohne Kündigung verlängern oder in den Monatsvertrag wechseln."""
	heute = getdate(nowdate())
	for abo in frappe.get_all(
		"Subscription",
		filters={"tc_abo_art": HAUPT, "tc_laufzeit": JAHR, "tc_laufzeitende": ("<", heute), "status": ("!=", "Cancelled"), "tc_kuendigung_zum": ("is", "not set")},
		fields=["name", "tc_laufzeitende", "tc_nicht_verlaengern"],
	):
		monate = verlaengerung_monate()
		if abo.tc_nicht_verlaengern or not monate:
			werte = {"tc_laufzeit": MONAT, "tc_laufzeitbeginn": None, "tc_laufzeitende": None, "tc_nachlass": 0, "tc_nicht_verlaengern": 0}
		else:
			beginn = add_days(abo.tc_laufzeitende, 1)
			werte = {"tc_laufzeitbeginn": beginn, "tc_laufzeitende": laufzeitende(beginn, monate)}
		frappe.db.set_value("Subscription", abo.name, werte)
		nach_speichern(frappe.get_doc("Subscription", abo.name))
