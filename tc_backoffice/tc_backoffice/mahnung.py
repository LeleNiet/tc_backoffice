"""BO-15: Mahnung und Vorschlag „nur lesen“.

Die Mahnstufen sind das Mahnwesen von ERPNext (Dunning) mit drei Mahnarten: Zahlungserinnerung,
1. und 2. Mahnung. ERPNext zählt die Stufe je Rechnung selbst (Overdue Payment.dunning_level) und
öffnet eine erledigte Mahnung wieder, sobald die Rechnung erneut offen ist (z. B. Rückgabe einer
Lastschrift). Damit gilt nach einer Rückgabe sofort die Stufe von vorher.

Der tägliche Lauf legt die nächste fällige Stufe an. Nach der 2. Mahnung und ihrer Frist legt er einen
Vorschlag „nur lesen“ an. Entscheiden tut ein Gründer, der den Kunden nicht betreut; erst dann schränkt
`wechsel.einschraenkung_setzen` den Zugang im Produkt ein. Nach Zahlungseingang hebt
`wechsel.zahlung_gebucht` nur eine Einschränkung wegen Zahlungsverzug auf; offene Vorschläge
werden hier erledigt.
"""

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, now_datetime, nowdate

from tc_backoffice import wechsel
from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.produkt import kundennummer
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen

# Mahnarten in der Reihenfolge der Stufen (Feld dunning_type; der Name trägt das Firmenkürzel)
STUFEN = ("TC Zahlungserinnerung", "TC 1. Mahnung", "TC 2. Mahnung")
VORSCHLAG = "TC Einschraenkungsvorschlag"
ANRUF_ROLLEN = ("TC Onboarding Support", "TC Buchhaltung", "TC Geschäftsführung")


def mahnart(stufe: int, company: str | None = None) -> str | None:
	"""Name der Mahnart für Stufe 1 bis 3."""
	return frappe.db.get_value(
		"Dunning Type", {"dunning_type": STUFEN[stufe - 1], "company": company or firma()}, "name"
	)


# --- Mahnlauf ---------------------------------------------------------------------------------


def mahnlauf(heute=None):
	"""Planer, täglich: nächste Mahnstufe je überfälliger Rechnung, danach Vorschläge „nur lesen“."""
	e = einstellungen()
	if not e.mahnung_aktiv:
		return
	heute = getdate(heute or nowdate())
	angelegt = []
	for rechnung in _ueberfaellige_rechnungen(heute):
		stufe = naechste_stufe(rechnung, heute)
		if not stufe:
			continue
		frappe.db.savepoint("tc_mahnung")
		try:
			angelegt.append(mahnung_anlegen(rechnung.name, stufe, heute))
		except Exception:
			frappe.db.rollback(save_point="tc_mahnung")
			frappe.log_error(title=f"TC Mahnung zu {rechnung.name} fehlgeschlagen")
	vorschlaege_anlegen(heute)
	erledigte_schliessen()
	return angelegt


def _ueberfaellige_rechnungen(heute):
	return frappe.get_all(
		"Sales Invoice",
		filters={"docstatus": 1, "is_return": 0, "outstanding_amount": [">", 0], "due_date": ["<", heute]},
		fields=["name", "customer", "company", "due_date"],
		order_by="due_date asc, name asc",
	)


def _mahnungen(rechnung: str, docstatus: int) -> list[frappe._dict]:
	op = frappe.qb.DocType("Overdue Payment")
	d = frappe.qb.DocType("Dunning")
	return (
		frappe.qb.from_(op)
		.join(d)
		.on(d.name == op.parent)
		.select(d.name, d.posting_date, d.dunning_type, d.status)
		.where((op.sales_invoice == rechnung) & (op.parenttype == "Dunning") & (d.docstatus == docstatus))
		.distinct()
		.orderby(d.posting_date)
		.run(as_dict=True)
	)


def naechste_stufe(rechnung, heute) -> int | None:
	"""Stufe (1 bis 3), die heute fällig ist, oder None. Ein offener Entwurf hält die Rechnung an."""
	if _mahnungen(rechnung.name, 0):
		return None
	gebucht = _mahnungen(rechnung.name, 1)
	stufe = len(gebucht) + 1
	if stufe > len(STUFEN):
		return None
	e = einstellungen()
	if gebucht:
		frist = add_days(max(getdate(m.posting_date) for m in gebucht), e.mahnung_abstand_tage)
	else:
		frist = add_days(rechnung.due_date, e.mahnung_erinnerung_tage)
	return stufe if getdate(heute) >= getdate(frist) else None


def mahnung_anlegen(rechnung: str, stufe: int, heute=None) -> str:
	"""Mahnung der Stufe zur Rechnung über die Zuordnung von ERPNext. Bucht und sendet nur mit Schalter."""
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

	si = frappe.get_doc("Sales Invoice", rechnung)
	art = mahnart(stufe, si.company)
	if not art:
		frappe.throw(
			_("Mahnart {0} fehlt für {1}. Bitte die Einrichtung ausführen.").format(
				STUFEN[stufe - 1], si.company
			)
		)
	doc = create_dunning(rechnung, ignore_permissions=True)
	doc.posting_date = getdate(heute or nowdate())
	art_doc = frappe.get_cached_doc("Dunning Type", art)
	doc.dunning_type = art
	doc.dunning_fee = flt(art_doc.dunning_fee) / (flt(doc.conversion_rate) or 1)
	doc.rate_of_interest = art_doc.rate_of_interest
	doc.income_account = art_doc.income_account
	doc.cost_center = art_doc.cost_center
	doc.contact_email = si.contact_email or frappe.db.get_value("Customer", si.customer, "email_id")
	# Die Rechnung trägt die Systemsprache (oft „en“); gibt es dafür keinen Mahntext, gilt der
	# Standardtext der Mahnart, statt die Mahnung ohne Text anzulegen.
	if doc.language and not frappe.db.exists(
		"Dunning Letter Text", {"parent": art, "language": doc.language}
	):
		doc.language = frappe.db.get_value(
			"Dunning Letter Text", {"parent": art, "is_default_language": 1}, "language"
		)
	doc.get_dunning_letter_text()
	doc.flags.ignore_permissions = True
	doc.insert()
	if einstellungen().mahnung_versenden:
		doc.submit()
		versenden(doc)
	return doc.name


def versenden(doc) -> bool:
	"""Gebuchte Mahnung als PDF an den Kunden (Communication von Frappe, über die Mail-Warteschlange).
	Scheitert das Senden, bleibt die Mahnung gebucht; dann sendet ein Mensch sie von Hand."""
	if not doc.contact_email:
		doc.add_comment(
			"Info", _("Keine E-Mail-Adresse am Kunden oder an der Rechnung: bitte von Hand senden.")
		)
		return False
	try:
		_senden(doc)
	except Exception:
		frappe.log_error(title=f"TC Mahnung {doc.name} nicht gesendet")
		doc.add_comment("Info", _("Senden fehlgeschlagen: bitte von Hand senden (siehe Fehlerprotokoll)."))
		return False
	return True


def _senden(doc):
	from frappe.core.doctype.communication.email import make

	stufe = frappe.db.get_value("Dunning Type", doc.dunning_type, "dunning_type") or _("Mahnung")
	rechnungen = ", ".join(sorted({z.sales_invoice for z in doc.overdue_payments}))
	make(
		doctype="Dunning",
		name=doc.name,
		subject=_("{0} zu Rechnung {1}").format(stufe.removeprefix("TC "), rechnungen),
		content=(doc.body_text or "") + (doc.closing_text or ""),
		recipients=doc.contact_email,
		send_email=True,
		attachments=[
			{"print_format_attachment": 1, "doctype": "Dunning", "name": doc.name, "lang": doc.language}
		],
	)


# --- Vorschlag „nur lesen“ --------------------------------------------------------------------


def vorschlaege_anlegen(heute=None) -> list[str]:
	"""Nach der Frist der 2. Mahnung: Vorschlag „nur lesen“, je Kunde höchstens ein offener."""
	heute = getdate(heute or nowdate())
	tage = einstellungen().mahnung_vorschlag_tage
	arten = frappe.get_all("Dunning Type", filters={"dunning_type": STUFEN[-1]}, pluck="name")
	if not arten:
		return []
	neu = []
	for m in frappe.get_all(
		"Dunning",
		filters={
			"docstatus": 1,
			"status": "Unresolved",
			"dunning_type": ["in", arten],
			"posting_date": ["<=", add_days(heute, -tage)],
		},
		fields=["name", "customer"],
		order_by="posting_date asc",
	):
		if frappe.db.exists(VORSCHLAG, {"mahnung": m.name}) or frappe.db.exists(
			VORSCHLAG, {"kunde": m.customer, "status": "Offen"}
		):
			continue
		if not wechsel.ueberfaellig(m.customer) or _nur_lesen(m.customer):
			continue
		neu.append(_vorschlag(m.customer, m.name, heute))
	return neu


def _nur_lesen(kunde: str) -> bool:
	nummer = kundennummer(kunde)
	return bool(nummer and wechsel._zustand(nummer)[0] == "nur_lesen")


def offen_ueberfaellig(kunde: str) -> float:
	betraege = frappe.get_all(
		"Sales Invoice",
		filters={
			"customer": kunde,
			"docstatus": 1,
			"outstanding_amount": [">", 0],
			"due_date": ["<", nowdate()],
		},
		pluck="outstanding_amount",
	)
	return flt(sum(flt(b, 2) for b in betraege), 2)


def _vorschlag(kunde: str, mahnung: str, heute) -> str:
	from tc_backoffice.meldungen import raven_melden

	doc = frappe.get_doc(
		{
			"doctype": VORSCHLAG,
			"kunde": kunde,
			"mahnung": mahnung,
			"offener_betrag": offen_ueberfaellig(kunde),
			"betreut_von": frappe.db.get_value("Customer", kunde, "account_manager"),
			"angelegt_am": heute,
			"status": "Offen",
		}
	).insert(ignore_permissions=True)
	raven_melden(
		_(
			"Vorschlag „nur lesen“ für {0}: {1} € überfällig nach der 2. Mahnung. Anruf und Freigabe durch einen Gründer: {2}"
		).format(
			doc.kundenname or kunde, frappe.format(doc.offener_betrag, {"fieldtype": "Currency"}), doc.name
		)
	)
	return doc.name


def _offener_vorschlag(name: str):
	doc = frappe.get_doc(VORSCHLAG, name)
	if doc.status != "Offen":
		frappe.throw(_("Der Vorschlag ist nicht mehr offen ({0}).").format(_(doc.status)))
	return doc


@frappe.whitelist()
def anruf_vermerken(vorschlag: str, notiz: str) -> None:
	"""Anruf beim Kunden mit Ankündigung der Einschränkung."""
	frappe.only_for(ANRUF_ROLLEN)
	if not (notiz or "").strip():
		frappe.throw(_("Bitte den Anruf kurz beschreiben."))
	doc = _offener_vorschlag(vorschlag)
	doc.update({"anruf_am": now_datetime(), "anruf_von": frappe.session.user, "anruf_notiz": notiz.strip()})
	doc.save(ignore_permissions=True)


def _entscheider_pruefen(doc):
	frappe.only_for(wechsel.GRUENDER_ROLLEN)
	betreuer = frappe.db.get_value("Customer", doc.kunde, "account_manager") or doc.betreut_von
	if betreuer and betreuer == frappe.session.user:
		frappe.throw(
			_("Wer den Kunden betreut, entscheidet nicht über die Einschränkung."), frappe.PermissionError
		)


@frappe.whitelist()
def freigeben(vorschlag: str, begruendung: str = "") -> str:
	"""Gründer gibt „nur lesen“ wegen Zahlungsverzug frei; das Produkt schränkt danach ein."""
	doc = _offener_vorschlag(vorschlag)
	_entscheider_pruefen(doc)
	if einstellungen().mahnung_anruf_pflicht and not doc.anruf_am:
		frappe.throw(_("Vor der Freigabe den Anruf beim Kunden vermerken."))
	if not wechsel.ueberfaellig(doc.kunde):
		frappe.throw(_("Beim Kunden ist nichts mehr überfällig. Der Vorschlag wird erledigt."))
	anlass = _("Vorschlag {0} nach 2. Mahnung {1}").format(doc.name, doc.mahnung)
	if begruendung:
		anlass += ": " + begruendung
	auftrag = wechsel.einschraenkung_setzen(doc.kunde, wechsel.ZAHLUNGSVERZUG, anlass)
	_entscheiden(doc, "Freigegeben", begruendung, auftrag)
	return auftrag


@frappe.whitelist()
def ablehnen(vorschlag: str, begruendung: str) -> None:
	doc = _offener_vorschlag(vorschlag)
	_entscheider_pruefen(doc)
	if not (begruendung or "").strip():
		frappe.throw(_("Bitte die Ablehnung begründen."))
	_entscheiden(doc, "Abgelehnt", begruendung.strip())


def _entscheiden(doc, status: str, begruendung: str = "", auftrag: str | None = None):
	doc.update(
		{
			"status": status,
			"entschieden_von": frappe.session.user,
			"entschieden_am": now_datetime(),
			"begruendung": begruendung or doc.begruendung,
			"auftrag": auftrag,
		}
	)
	doc.save(ignore_permissions=True)


def erledigte_schliessen(kunde: str | None = None) -> list[str]:
	"""Offene Vorschläge ohne Überfälliges sind erledigt (Zahlung, Rechnungskorrektur, Ausbuchung)."""
	filters = {"status": "Offen"}
	if kunde:
		filters["kunde"] = kunde
	erledigt = []
	for v in frappe.get_all(VORSCHLAG, filters=filters, fields=["name", "kunde"]):
		if wechsel.ueberfaellig(v.kunde):
			continue
		doc = frappe.get_doc(VORSCHLAG, v.name)
		doc.status = "Erledigt"
		doc.begruendung = _("Nichts mehr überfällig")
		doc.save(ignore_permissions=True)
		erledigt.append(v.name)
	return erledigt


def zahlung_gebucht(doc, method=None):
	"""Hook an Payment Entry.on_submit (nach wechsel.zahlung_gebucht): offene Vorschläge erledigen."""
	if doc.payment_type == "Receive" and doc.party_type == "Customer":
		erledigte_schliessen(doc.party)
