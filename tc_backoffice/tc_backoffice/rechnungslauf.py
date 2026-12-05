"""BO-12: Prüfung, Buchung und Versand der Monatsrechnungen.

Nach dem Anhängen der Verbrauchszeilen (BO-11) durchläuft jede Rechnung feste Prüfregeln. Ohne
Befund wird sie gebucht und von der Absenderadresse der Einstellungen verschickt, als XRechnung mit
PDF oder als ZUGFeRD. Beide Dateien hängen als Archiv an der Rechnung. Mit Befund bleibt sie Entwurf,
steht in der Liste „TC Rechnungslauf“ (Schritt „Ausnahme“) und wird in Raven gemeldet. Die
Geschäftsführung gibt sie frei.

Der Stand steht je Abo und Monat im „TC Rechnungslauf“. Jeder Schritt prüft, ob er schon erledigt ist.
Ein abgebrochener Lauf setzt dort fort. Buchung und Versand stehen mit der Mail in der Warteschlange
in derselben Transaktion, damit nichts doppelt hinausgeht.
"""

from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

from tc_backoffice import abrechnung
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen

DRUCKVORLAGE = "TC Rechnung"
ERGAENZT, AUSNAHME, WARTET = "Ergänzt", "Ausnahme", "Wartet auf Freigabe"
GEBUCHT, VERSENDET, KEIN_VERSAND = "Gebucht", "Versendet", "Kein Versand"
OFFEN = (ERGAENZT, GEBUCHT)
FREIGEBER = ("TC Geschäftsführung",)
MINDESTMONATE_ABWEICHUNG = 2  # die Abweichung zum Vormonat zählt ab dem dritten Monat


# --- Stand je Abo und Monat ------------------------------------------------------------------


def anlegen(rechnung, gutschriften=()) -> str:
	"""Legt den Stand für eine ergänzte Rechnung an (aus abrechnung.zeilen_anhaengen)."""
	monat = abrechnung.monat_von(rechnung.from_date)
	name = f"{rechnung.subscription}-{monat}"
	if frappe.db.exists("TC Rechnungslauf", name):
		return name
	return (
		frappe.get_doc(
			{
				"doctype": "TC Rechnungslauf",
				"abo": rechnung.subscription,
				"kunde": rechnung.customer,
				"monat": monat,
				"rechnung": rechnung.name,
				"schritt": ERGAENZT,
				"betrag": rechnung.grand_total,
				"gutschriften": "\n".join(gutschriften),
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _setzen(lauf: str, **werte):
	frappe.db.set_value("TC Rechnungslauf", lauf, werte, update_modified=True)


# --- Prüfregeln: jede gibt einen Befund oder None zurück -------------------------------------


def _ue_zeilen(doc):
	return [z for z in doc.items if z.item_code in abrechnung.PAKET_ARTIKEL.values()]


def _zugehoerige(doc):
	"""Rechnung und ihre Rechnungskorrekturen aus demselben Lauf."""
	namen = frappe.get_all(
		"Sales Invoice",
		filters={"tc_nutzungsmeldung": doc.tc_nutzungsmeldung, "subscription": doc.subscription, "docstatus": ["<", 2]},
		pluck="name",
	)
	return [doc] + [frappe.get_doc("Sales Invoice", n) for n in namen if n != doc.name]


def regel_meldung_vorhanden(doc, abo):
	if not doc.get("tc_nutzungsmeldung") or not frappe.db.exists("TC Nutzungsmeldung", doc.tc_nutzungsmeldung):
		return _("Keine Nutzungsmeldung an der Rechnung.")


def regel_summe_wie_meldung(doc, abo):
	"""Summe der Meldung (nach Preisliste und Nachlass, je Zeile gerundet) gleich Summe der Rechnung."""
	from tc_backoffice.abo import nachlass_am

	if not doc.get("tc_nutzungsmeldung"):
		return None
	meldung = frappe.get_doc("TC Nutzungsmeldung", doc.tc_nutzungsmeldung)
	haupt = abo.name if abo.tc_abo_art != "Neben-Abo" else abo.tc_haupt_abo
	soll_ue, soll = Decimal(0), Decimal(0)
	for z in abrechnung._zeilen_fuer(abo, meldung.zeilen):
		menge = Decimal(str(z.ue)).quantize(abrechnung.CENT)
		liste = abrechnung.listenpreis(abrechnung.PAKET_ARTIKEL[z.paket], doc.selling_price_list)
		nachlass = nachlass_am(haupt, abrechnung.monatsanfang(z.leistungsmonat)) or 0
		soll_ue += menge
		soll += abrechnung.zeilenbetrag(menge, abrechnung.einzelpreis(liste, nachlass))
	ist_ue, ist = Decimal(0), Decimal(0)
	for rechnung in _zugehoerige(doc):
		for z in _ue_zeilen(rechnung):
			ist_ue += Decimal(str(z.qty)).quantize(abrechnung.CENT)
			ist += abrechnung.cent(z.amount)
	if (soll_ue, soll) != (ist_ue, ist):
		return _("Summe der Meldung {0} UE / {1} € weicht von der Rechnung {2} UE / {3} € ab.").format(soll_ue, soll, ist_ue, ist)


def regel_preise_wie_preisliste(doc, abo):
	from tc_backoffice.abo import GRUNDGEBUEHR_ARTIKEL, nachlass_am

	haupt = abo.name if abo.tc_abo_art != "Neben-Abo" else abo.tc_haupt_abo
	for z in doc.items:
		if z.item_code in abrechnung.PAKET_ARTIKEL.values():
			liste = abrechnung.listenpreis(z.item_code, doc.selling_price_list)
			nachlass = Decimal(str(nachlass_am(haupt, abrechnung.monatsanfang(z.tc_leistungsmonat)) or 0))
			if abrechnung.cent(z.price_list_rate) != liste or Decimal(str(z.discount_percentage or 0)) != nachlass:
				return _("Zeile {0}: Preis {1} € / Nachlass {2} % statt {3} € / {4} %.").format(
					z.idx, z.price_list_rate, z.discount_percentage or 0, liste, nachlass
				)
			if abrechnung.cent(z.rate) != abrechnung.einzelpreis(liste, nachlass):
				return _("Zeile {0}: Einzelpreis {1} € statt {2} €.").format(z.idx, z.rate, abrechnung.einzelpreis(liste, nachlass))
		elif z.item_code == GRUNDGEBUEHR_ARTIKEL:
			plan = frappe.db.get_value(
				"Subscription Plan", {"name": ["in", [p.plan for p in abo.plans]], "item": GRUNDGEBUEHR_ARTIKEL}, ["cost", "price_determination", "price_list"], as_dict=True
			)
			hoechstens = abrechnung.cent(plan.cost) if plan and plan.price_determination == "Fixed Rate" else None
			if plan and plan.price_determination == "Based On Price List":
				hoechstens = abrechnung.listenpreis(GRUNDGEBUEHR_ARTIKEL, plan.price_list)
			if hoechstens is not None and abrechnung.cent(z.rate) > hoechstens:
				return _("Grundgebühr {0} € über dem Preis {1} €.").format(z.rate, hoechstens)


def regel_kein_zweiter_zeitraum(doc, abo):
	doppelt = frappe.db.get_value(
		"Sales Invoice",
		{
			"subscription": doc.subscription,
			"docstatus": 1,
			"is_return": 0,
			"name": ["!=", doc.name],
			"from_date": ["<=", doc.to_date],
			"to_date": [">=", doc.from_date],
		},
		"name",
	)
	if doppelt:
		return _("Für den Zeitraum gibt es schon die Rechnung {0}.").format(doppelt)


def regel_betrag(doc, abo):
	if flt(doc.grand_total, 2) < 0:
		return _("Der Betrag ist negativ.")
	grenze = flt(einstellungen().rechnung_obergrenze)
	if grenze and flt(doc.grand_total, 2) > grenze:
		return _("Der Betrag {0} € liegt über der Obergrenze {1} €.").format(flt(doc.grand_total, 2), grenze)


def regel_gutschrift(doc, abo):
	from tc_backoffice.gutschrift import braucht_freigabe, schwelle

	for korrektur in _zugehoerige(doc)[1:]:
		if braucht_freigabe(korrektur):
			return _("Rechnungskorrektur {0} über {1} € netto liegt ab der Schwelle {2} €: Freigabe der Geschäftsführung.").format(
				korrektur.name, abs(flt(korrektur.net_total, 2)), schwelle()
			)


def regel_e_rechnung(doc, abo):
	if "eu_einvoice" not in frappe.get_installed_apps():
		return None
	for rechnung in _zugehoerige(doc):
		if not rechnung.get("einvoice_is_correct"):
			fehler = (rechnung.get("validation_errors") or "").strip().splitlines()[:3]
			return _("Die E-Rechnung {0} besteht die Formatprüfung nicht: {1}").format(rechnung.name, " ".join(fehler))


def regel_abweichung_vormonat(doc, abo):
	frueher = frappe.get_all(
		"Sales Invoice",
		filters={
			"subscription": doc.subscription,
			"docstatus": 1,
			"is_return": 0,
			"tc_nutzungsmeldung": ["is", "set"],
			"from_date": ["<", doc.from_date],
		},
		fields=["net_total"],
		order_by="from_date desc",
	)
	if len(frueher) < MINDESTMONATE_ABWEICHUNG:
		return None
	vormonat = flt(frueher[0].net_total, 2)
	grenze = flt(einstellungen().abweichung_vormonat)
	if not vormonat or not grenze:
		return None
	abweichung = abs(flt(doc.net_total, 2) - vormonat) / vormonat * 100
	if abweichung > grenze:
		return _("Der Betrag weicht um {0} % vom Vormonat ab (erlaubt {1} %).").format(round(abweichung, 1), grenze)


REGELN = (
	regel_meldung_vorhanden,
	regel_summe_wie_meldung,
	regel_preise_wie_preisliste,
	regel_kein_zweiter_zeitraum,
	regel_betrag,
	regel_gutschrift,
	regel_e_rechnung,
	regel_abweichung_vormonat,
)


def pruefen(doc) -> list[str]:
	abo = frappe.get_doc("Subscription", doc.subscription)
	return [b for b in (regel(doc, abo) for regel in REGELN) if b]


# --- Rechnungskorrektur statt negativer Rechnung -----------------------------------------------------


def gutschrift_anlegen(ursprung: str, zeilen: list[dict], rechnung) -> str:
	"""Rechnungskorrektur zur ursprünglichen Rechnung mit den Stornozeilen (Menge negativ).

	Umsatzsteuerlich ist eine Gutschrift die Abrechnung durch den Empfänger; Bezeichnung deshalb
	„Rechnungskorrektur“ (Entscheidung 5.12.2026). Interne Namen tragen noch „gutschrift“."""
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

	original = frappe.get_doc("Sales Invoice", ursprung)
	gs = make_sales_return(ursprung)
	gs.set("items", [])
	for d in zeilen:
		bezug = next((o for o in original.items if o.item_code == d["item_code"] and o.tc_standort_id == d.get("tc_standort_id")), None)
		bezug = bezug or next((o for o in original.items if o.item_code == d["item_code"]), None)
		gs.append("items", {**d, "sales_invoice_item": bezug.name if bezug else None, "income_account": bezug.income_account if bezug else None})
	gs.set_posting_time = 1
	gs.posting_date = rechnung.posting_date
	gs.subscription = rechnung.subscription
	gs.tc_nutzungsmeldung = rechnung.tc_nutzungsmeldung
	gs.set("payment_schedule", [])
	gs.flags.ignore_permissions = True
	gs.insert()
	return gs.name


# --- Ablauf -----------------------------------------------------------------------------------


def fortsetzen(lauf: str) -> str:
	"""Einen Lauf so weit bringen, wie es ohne Menschen geht. Gibt den neuen Schritt zurück."""
	stand = frappe.get_doc("TC Rechnungslauf", lauf)
	if stand.schritt == ERGAENZT:
		doc = frappe.get_doc("Sales Invoice", stand.rechnung)
		if doc.docstatus != 0:
			_setzen(lauf, schritt=GEBUCHT)
			return fortsetzen(lauf)
		_leer = _ohne_leistung(doc)
		if _leer:
			_setzen(lauf, schritt=KEIN_VERSAND, befunde=_leer)
			return KEIN_VERSAND
		befunde = pruefen(doc)
		_setzen(lauf, betrag=doc.grand_total, befunde="\n".join(befunde))
		if befunde:
			_setzen(lauf, schritt=AUSNAHME)
			_melden(stand, befunde)
			return AUSNAHME
		if not einstellungen().versand_aktiv:
			_setzen(lauf, schritt=WARTET)
			return WARTET
		buchen(lauf)
	stand.reload()
	if stand.schritt == GEBUCHT:
		return versenden(lauf)
	return stand.schritt


def _ohne_leistung(doc) -> str | None:
	from tc_backoffice.abo import PLATZHALTER_ARTIKEL

	if doc.items and all(z.item_code == PLATZHALTER_ARTIKEL for z in doc.items):
		return _("Keine Leistung im Monat: nur der Platzhalter über 0 €, nicht gebucht und nicht verschickt.")


def _gutschriften(stand) -> list[str]:
	return [n for n in (stand.gutschriften or "").split() if frappe.db.exists("Sales Invoice", n)]


def buchen(lauf: str):
	stand = frappe.get_doc("TC Rechnungslauf", lauf)
	gebucht = []
	for name in [stand.rechnung, *_gutschriften(stand)]:
		doc = frappe.get_doc("Sales Invoice", name)
		if doc.docstatus == 0:
			doc.flags.ignore_permissions = True
			doc.submit()  # vergibt die endgültige RE-/RK-Nummer (nummern.endgueltige_nummer)
		gebucht.append(doc.name)
	# Die Rechnung folgt als Verknüpfung der neuen Nummer von selbst, die Liste der Korrekturen nicht
	_setzen(lauf, schritt=GEBUCHT, gebucht_am=now_datetime(), gutschriften="\n".join(gebucht[1:]))


def versenden(lauf: str) -> str:
	"""Rechnung und Rechnungskorrekturen verschicken und archivieren. Über 0 € nichts."""
	stand = frappe.get_doc("TC Rechnungslauf", lauf)
	if stand.versendet_am:
		return stand.schritt
	doc = frappe.get_doc("Sales Invoice", stand.rechnung)
	if flt(doc.grand_total, 2) == 0 and not _gutschriften(stand):
		_setzen(lauf, schritt=KEIN_VERSAND, befunde=_("Rechnung über 0 € wird nicht verschickt."))
		return KEIN_VERSAND
	empfaenger = rechnungsadresse(doc)
	if not empfaenger:
		_setzen(lauf, befunde=_("Keine E-Mail-Adresse für Rechnungen am Kunden."))
		_melden(stand, [_("Gebucht, aber keine E-Mail-Adresse für Rechnungen am Kunden.")])
		return GEBUCHT
	if not postausgang():
		_setzen(lauf, befunde=_("Kein Postausgang für Rechnungen eingerichtet (E-Mail-Konto in Frappe)."))
		_melden(stand, [_("Gebucht, aber kein Postausgang für Rechnungen eingerichtet.")])
		return GEBUCHT
	anhaenge = []
	for name in [doc.name, *_gutschriften(stand)]:
		anhaenge += dateien(frappe.get_doc("Sales Invoice", name))
	frappe.sendmail(
		recipients=[empfaenger],
		sender=einstellungen().rechnung_absender,
		subject=_("Rechnung {0}").format(doc.name),
		message=_mailtext(doc),
		attachments=anhaenge,
		reference_doctype="Sales Invoice",
		reference_name=doc.name,
		delayed=True,
	)
	_setzen(lauf, schritt=VERSENDET, versendet_am=now_datetime())
	return VERSENDET


def postausgang() -> str | None:
	"""E-Mail-Konto für den Versand: das der Absenderadresse, sonst das Standardkonto für ausgehende Mails."""
	absender = einstellungen().rechnung_absender
	return frappe.db.get_value("Email Account", {"email_id": absender, "enable_outgoing": 1}, "name") or frappe.db.get_value(
		"Email Account", {"default_outgoing": 1, "enable_outgoing": 1}, "name"
	)


def _mailtext(doc) -> str:
	return _(
		"<p>Guten Tag,</p><p>anbei erhalten Sie die Rechnung {0} vom {1} über {2}.</p>"
		"<p>Die E-Rechnung ist beigefügt, das PDF dient als lesbare Ansicht.</p><p>Mit freundlichen Grüßen<br>{3}</p>"
	).format(doc.name, frappe.format(doc.posting_date, "Date"), frappe.format(doc.grand_total, {"fieldtype": "Currency", "options": "currency"}, doc=doc), doc.company)


def rechnungsadresse(doc) -> str | None:
	if doc.get("contact_email"):
		return doc.contact_email
	if doc.customer_address:
		mail = frappe.db.get_value("Address", doc.customer_address, "email_id")
		if mail:
			return mail
	return frappe.db.get_value("Customer", doc.customer, "email_id")


def dateien(doc) -> list[dict]:
	"""PDF und E-Rechnung; beide hängen als Archiv (privat) an der Rechnung."""
	from tc_backoffice.rechnung.formate import ZUGFERD

	pdf = frappe.get_print("Sales Invoice", doc.name, DRUCKVORLAGE, as_pdf=True)
	if frappe.db.get_value("Customer", doc.customer, "tc_rechnungsformat") == ZUGFERD:
		from eu_einvoice.european_e_invoice.einvoice import attach_xml_to_pdf

		inhalt = [(f"{doc.name}.pdf", attach_xml_to_pdf(doc.name, pdf))]
	else:
		from eu_einvoice.european_e_invoice.einvoice import get_einvoice

		inhalt = [(f"{doc.name}.xml", get_einvoice(doc.name)), (f"{doc.name}.pdf", pdf)]
	for dateiname, daten in inhalt:
		_archivieren(doc, dateiname, daten)
	return [{"fname": n, "fcontent": d} for n, d in inhalt]


def _archivieren(doc, dateiname: str, daten: bytes):
	from frappe.utils.file_manager import save_file

	stamm, _punkt, endung = dateiname.rpartition(".")
	if frappe.db.exists(
		"File", {"attached_to_doctype": "Sales Invoice", "attached_to_name": doc.name, "file_name": ["like", f"{stamm}%.{endung}"]}
	):
		return
	save_file(dateiname, daten, "Sales Invoice", doc.name, is_private=1)


def _melden(stand, befunde):
	from tc_backoffice.meldungen import raven_melden

	raven_melden(
		_("Monatslauf: Rechnung {0} ({1}, {2}) braucht eine Freigabe: {3}").format(stand.rechnung, stand.kunde, stand.monat, " ".join(befunde))
	)


@frappe.whitelist()
def freigeben(lauf: str) -> str:
	"""Knopf am Rechnungslauf: Ausnahme oder wartende Rechnung buchen und verschicken."""
	frappe.only_for(FREIGEBER)
	stand = frappe.get_doc("TC Rechnungslauf", lauf)
	if stand.schritt not in (AUSNAHME, WARTET):
		frappe.throw(_("Der Lauf {0} wartet auf keine Freigabe.").format(lauf))
	wer = frappe.session.user
	_setzen(lauf, freigegeben_von=wer)
	frappe.get_doc("Sales Invoice", stand.rechnung).add_comment("Info", _("Im Monatslauf freigegeben von {0}.").format(wer))
	# Gebucht und verschickt wird wie im automatischen Lauf als System, nachdem die Rolle geprüft ist;
	# die Geschäftsführung braucht dafür keine Rechte auf Artikel, Konten und Steuern.
	frappe.set_user("Administrator")
	try:
		buchen(lauf)
		return versenden(lauf)
	finally:
		frappe.set_user(wer)


def alle_fortsetzen() -> dict:
	"""Teil des Monatslaufs: alle offenen Läufe fortsetzen; Fehler je Lauf halten die übrigen nicht auf."""
	ergebnis = {}
	for lauf in frappe.get_all("TC Rechnungslauf", filters={"schritt": ["in", OFFEN]}, pluck="name", order_by="creation asc"):
		frappe.db.savepoint("tc_rechnungslauf")
		try:
			schritt = fortsetzen(lauf)
		except Exception:
			frappe.db.rollback(save_point="tc_rechnungslauf")
			frappe.log_error(title=f"TC Rechnungslauf {lauf}")
			schritt = "Fehler"
		ergebnis[schritt] = ergebnis.get(schritt, 0) + 1
		abrechnung._festschreiben()
	return ergebnis
