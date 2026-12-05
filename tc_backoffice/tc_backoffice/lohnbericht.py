"""Monatsbericht für den Lohn (Plan, Apps und Module, Working Time).

Einmal im Monat gehen Stunden, Urlaub und Krankheitstage je Person an den Steuerberater, der damit
den Lohn rechnet. Quelle: gebuchte Einträge von Working Time und genehmigte Abwesenheiten aus
Frappe HR. Es stehen nur Zahlen im Bericht, nie Gründe oder Diagnosen.

Versand per Schalter in den TC Einstellungen (ab Werk aus), je Monat höchstens einmal.
"""

import re
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _
from frappe.utils import add_months, get_first_day, get_last_day, getdate, today

from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen

URLAUB = "Urlaub"
KRANKHEIT = "Krankheit"
UNBEZAHLT = "Unbezahlter Urlaub"
HUNDERTSTEL = Decimal("0.01")


def _zeitraum(monat: str) -> tuple:
	"""Monat als JJJJ-MM → erster und letzter Tag."""
	if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", monat or ""):
		frappe.throw(_("Monat bitte als JJJJ-MM angeben."))
	erster = getdate(f"{monat}-01")
	return erster, getdate(get_last_day(erster))


def _feiertage(liste: str | None, von, bis) -> set:
	if not liste:
		return set()
	return {
		getdate(t)
		for t in frappe.get_all(
			"Holiday", filters={"parent": liste, "holiday_date": ["between", [von, bis]]}, pluck="holiday_date"
		)
	}


def _feiertagsliste(mitarbeiter: dict) -> str | None:
	return mitarbeiter.holiday_list or frappe.get_cached_value("Company", mitarbeiter.company, "default_holiday_list")


def abwesenheit_tage(antrag: dict, von, bis, feiertage: set) -> Decimal:
	"""Tage eines Antrags im Zeitraum [von, bis], ohne Feiertage und Wochenenden der Liste
	(außer die Art zählt sie mit), halber Tag als 0,5."""
	start, ende = max(getdate(antrag.from_date), von), min(getdate(antrag.to_date), bis)
	if start > ende:
		return Decimal(0)
	mit_feiertagen = frappe.get_cached_value("Leave Type", antrag.leave_type, "include_holiday")
	tage = Decimal(0)
	tag = start
	while tag <= ende:
		if mit_feiertagen or tag not in feiertage:
			tage += 1
		tag = frappe.utils.add_days(tag, 1)
	if antrag.half_day:
		halb = getdate(antrag.half_day_date) if antrag.half_day_date else getdate(antrag.from_date)
		if getdate(antrag.from_date) == getdate(antrag.to_date):
			halb = getdate(antrag.from_date)
		if start <= halb <= ende and (mit_feiertagen or halb not in feiertage):
			tage -= Decimal("0.5")
	return tage


def zeilen(monat: str) -> list[dict]:
	von, bis = _zeitraum(monat)
	mitarbeiter = frappe.get_all(
		"Employee",
		filters={"date_of_joining": ["<=", bis]},
		fields=["name", "employee_name", "company", "holiday_list", "date_of_joining", "relieving_date", "status"],
		order_by="employee_name asc",
	)
	ergebnis = []
	for m in mitarbeiter:
		if m.relieving_date and getdate(m.relieving_date) < von:
			continue
		sekunden = frappe.get_all(
			"Working Time",
			filters={"employee": m.name, "docstatus": 1, "date": ["between", [von, bis]]},
			fields=["working_time"],
		)
		stunden = (Decimal(sum(int(z.working_time or 0) for z in sekunden)) / 3600).quantize(HUNDERTSTEL, ROUND_HALF_UP)
		feiertage = _feiertage(_feiertagsliste(m), von, bis)
		tage = {URLAUB: Decimal(0), KRANKHEIT: Decimal(0), UNBEZAHLT: Decimal(0)}
		for antrag in frappe.get_all(
			"Leave Application",
			filters={
				"employee": m.name,
				"docstatus": 1,
				"status": "Approved",
				"leave_type": ["in", list(tage)],
				"from_date": ["<=", bis],
				"to_date": [">=", von],
			},
			fields=["leave_type", "from_date", "to_date", "half_day", "half_day_date"],
		):
			tage[antrag.leave_type] += abwesenheit_tage(antrag, von, bis, feiertage)
		ergebnis.append(
			{
				"mitarbeiter": m.name,
				"name": m.employee_name,
				"eintritt": m.date_of_joining if von <= getdate(m.date_of_joining) <= bis else None,
				"austritt": m.relieving_date if m.relieving_date and von <= getdate(m.relieving_date) <= bis else None,
				"arbeitstage": len(sekunden),
				"stunden": stunden,
				"urlaub": tage[URLAUB],
				"krankheit": tage[KRANKHEIT],
				"unbezahlt": tage[UNBEZAHLT],
			}
		)
	return ergebnis


def spalten() -> list[dict]:
	return [
		{"fieldname": "mitarbeiter", "label": _("Personalnummer"), "fieldtype": "Link", "options": "Employee", "width": 130},
		{"fieldname": "name", "label": _("Name"), "fieldtype": "Data", "width": 180},
		{"fieldname": "eintritt", "label": _("Eintritt im Monat"), "fieldtype": "Date", "width": 120},
		{"fieldname": "austritt", "label": _("Austritt im Monat"), "fieldtype": "Date", "width": 120},
		{"fieldname": "arbeitstage", "label": _("Tage mit Arbeitszeit"), "fieldtype": "Int", "width": 120},
		{"fieldname": "stunden", "label": _("Stunden"), "fieldtype": "Float", "precision": 2, "width": 100},
		{"fieldname": "urlaub", "label": _("Urlaubstage"), "fieldtype": "Float", "precision": 1, "width": 110},
		{"fieldname": "krankheit", "label": _("Krankheitstage"), "fieldtype": "Float", "precision": 1, "width": 120},
		{"fieldname": "unbezahlt", "label": _("Unbezahlter Urlaub"), "fieldtype": "Float", "precision": 1, "width": 140},
	]


def vormonat(stichtag=None) -> str:
	return str(add_months(get_first_day(stichtag or today()), -1))[:7]


def excel(monat: str) -> bytes:
	from frappe.utils.xlsxutils import make_xlsx

	kopf = [s["label"] for s in spalten()]
	daten = [[z[s["fieldname"]] if not isinstance(z[s["fieldname"]], Decimal) else float(z[s["fieldname"]]) for s in spalten()] for z in zeilen(monat)]
	return make_xlsx([kopf, *daten], f"Lohnbericht {monat}").getvalue()


def senden(monat: str) -> None:
	e = einstellungen()
	firma = e.get("firma_name") or ""
	frappe.sendmail(
		recipients=[e.lohnbericht_empfaenger],
		subject=_("Lohnbericht {0} {1}").format(monat, firma).strip(),
		message=_(
			"Guten Tag,<br><br>anbei Stunden, Urlaubs- und Krankheitstage je Person für {0}.<br><br>Mit freundlichen Grüßen<br>{1}"
		).format(monat, firma),
		attachments=[{"fname": f"Lohnbericht-{monat}.xlsx", "fcontent": excel(monat)}],
	)


def taeglich(stichtag=None) -> str | None:
	"""Planer, täglich: Bericht des Vormonats ab dem eingestellten Tag einmal versenden."""
	e = einstellungen()
	if not e.get("lohnbericht_aktiv") or not e.get("lohnbericht_empfaenger"):
		return None
	tag = getdate(stichtag or today())
	if tag.day < (e.get("lohnbericht_tag") or 1):
		return None
	monat = vormonat(tag)
	if (e.get("lohnbericht_zuletzt") or "") >= monat:
		return None
	senden(monat)
	frappe.db.set_single_value("TC Einstellungen", "lohnbericht_zuletzt", monat)
	frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
	return monat
