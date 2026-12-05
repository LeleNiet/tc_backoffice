"""BO-11: Nutzungsmeldung und Verbrauchszeilen der Monatsrechnung.

ERPNext erzeugt zum Monatsende aus jedem Abo einen Rechnungsentwurf mit der Grundgebühr (BO-07).
Am 2. Werktag holt die eigene App je Träger die UE des Vormonats aus dem Produkt (Nutzungsmeldung,
Mandant und Monat eindeutig) und hängt eine Zeile je Standort und Paket an den Entwurf, dazu
Nachträge und Stornos früherer Monate mit Leistungsmonat und ursprünglicher Rechnung.

Geld: Einzelpreis aus der Preisliste, im Jahresvertrag abzüglich des Nachlasses als Zeilenrabatt,
auf den Cent gerundet; Zeilenbetrag = UE × Einzelpreis, auf den Cent gerundet (kaufmännisch).
"""

import datetime as dt
import re
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _
from frappe.utils import add_days, add_months, getdate, now_datetime, nowdate

from tc_backoffice.produkt import aufruf, kundennummer
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import dienst_aktiv, einstellungen

CENT = Decimal("0.01")
UE_MUSTER = re.compile(r"^-?\d+\.\d{2}$")
MONAT_MUSTER = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
PAKET_ARTIKEL = {"basic": "UE-BASIC", "premium": "UE-PREMIUM", "ultra": "UE-ULTRA"}
MONATSNAMEN = (
	"Januar", "Februar", "März", "April", "Mai", "Juni",
	"Juli", "August", "September", "Oktober", "November", "Dezember",
)
BUNDESLAENDER = {
	"Baden-Württemberg": "BW", "Bayern": "BY", "Berlin": "BE", "Brandenburg": "BB", "Bremen": "HB",
	"Hamburg": "HH", "Hessen": "HE", "Mecklenburg-Vorpommern": "MV", "Niedersachsen": "NI",
	"Nordrhein-Westfalen": "NW", "Rheinland-Pfalz": "RP", "Saarland": "SL", "Sachsen": "SN",
	"Sachsen-Anhalt": "ST", "Schleswig-Holstein": "SH", "Thüringen": "TH",
}


# --- Rechnen --------------------------------------------------------------------------------


def cent(wert) -> Decimal:
	return Decimal(str(wert)).quantize(CENT, rounding=ROUND_HALF_UP)


def ue(text) -> Decimal:
	"""UE aus dem Produkt: Zeichenkette mit genau zwei Nachkommastellen."""
	text = str(text)
	if not UE_MUSTER.match(text):
		frappe.throw(_("Ungültige UE-Angabe aus dem Produkt: {0}").format(text))
	return Decimal(text)


def einzelpreis(listenpreis, nachlass_prozent=0) -> Decimal:
	return cent(Decimal(str(listenpreis)) * (Decimal(100) - Decimal(str(nachlass_prozent or 0))) / Decimal(100))


def zeilenbetrag(menge, preis) -> Decimal:
	return cent(Decimal(str(menge)) * Decimal(str(preis)))


# --- Kalender -------------------------------------------------------------------------------


def monat_von(tag) -> str:
	return getdate(tag).strftime("%Y-%m")


def monatsanfang(monat: str) -> dt.date:
	if not MONAT_MUSTER.match(monat or ""):
		frappe.throw(_("Ungültiger Monat: {0}").format(monat))
	return dt.date(int(monat[:4]), int(monat[5:]), 1)


def monatsname(monat: str) -> str:
	anfang = monatsanfang(monat)
	return f"{MONATSNAMEN[anfang.month - 1]} {anfang.year}"


def feiertage(jahr: int) -> set:
	import holidays

	land = einstellungen().get("bundesland_sitz")
	return set(holidays.country_holidays("DE", subdiv=BUNDESLAENDER.get(land), years=jahr).keys())


def werktag(jahr: int, monat: int, nummer: int = 2) -> dt.date:
	"""n-ter Werktag eines Monats: Montag bis Freitag ohne Feiertage am Sitz (Einstellung „Bundesland des Sitzes“)."""
	frei = feiertage(jahr)
	tag, gezaehlt = dt.date(jahr, monat, 1), 0
	while True:
		if tag.weekday() < 5 and tag not in frei:
			gezaehlt += 1
			if gezaehlt == nummer:
				return tag
		tag += dt.timedelta(days=1)


def rechnungsdatum(leistungsmonat: str) -> dt.date:
	"""Rechnungsdatum der Monatsrechnung: 2. Werktag des Folgemonats."""
	folge = getdate(add_months(monatsanfang(leistungsmonat), 1))
	return werktag(folge.year, folge.month, 2)


# --- Nutzungsmeldung ------------------------------------------------------------------------


def _ursprung(kunde: str, leistungsmonat: str) -> str | None:
	anfang = monatsanfang(leistungsmonat)
	ende = add_days(add_months(anfang, 1), -1)
	return frappe.db.get_value(
		"Sales Invoice",
		{"customer": kunde, "docstatus": 1, "from_date": ["between", [anfang, ende]], "tc_nutzungsmeldung": ["is", "set"]},
		"name",
		order_by="posting_date desc",
	)


def meldung_holen(kunde: str, monat: str) -> str:
	"""Nutzung eines Monats aus dem Produkt holen. Eine vorhandene Meldung wird nie ersetzt."""
	monatsanfang(monat)
	nummer = kundennummer(kunde)
	if not nummer:
		frappe.throw(_("Kunde {0} hat keine Kundennummer.").format(kunde))
	vorhanden = frappe.db.get_value("TC Nutzungsmeldung", {"kundennummer": nummer, "monat": monat}, "name")
	if vorhanden:
		return vorhanden
	_status, n = aufruf("GET", f"/mandanten/{nummer}/nutzung/{monat}")
	if n.get("kundennummer") != nummer or n.get("monat") != monat:
		frappe.throw(_("Die Antwort des Produkts passt nicht zu {0} {1}.").format(nummer, monat))
	zeilen = []
	for z in n.get("zeilen") or []:
		zeilen.append(_zeile(z, "Monat", monat))
	for z in n.get("nachtraege") or []:
		menge = ue(z["ue"])
		zeile = _zeile(z, "Nachtrag" if menge >= 0 else "Storno", z["leistungsmonat"])
		zeile["ursprungsrechnung"] = _ursprung(kunde, z["leistungsmonat"])
		zeilen.append(zeile)
	doc = frappe.get_doc(
		{
			"doctype": "TC Nutzungsmeldung",
			"kunde": kunde,
			"kundennummer": nummer,
			"monat": monat,
			"status": "Gemeldet",
			"abgerufen_am": now_datetime(),
			"summe_ue": float(sum((ue(z["ue"]) for z in zeilen), Decimal(0))),
			"zeilen": zeilen,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _zeile(z: dict, art: str, leistungsmonat: str) -> dict:
	paket = (z.get("paket") or "").lower()
	if paket not in PAKET_ARTIKEL:
		frappe.throw(_("Unbekanntes Paket aus dem Produkt: {0}").format(z.get("paket")))
	monatsanfang(leistungsmonat)
	return {
		"art": art,
		"leistungsmonat": leistungsmonat,
		"standort_id": z["standort_id"],
		"standort_name": z.get("standort_name") or z["standort_id"],
		"paket": paket,
		"ue": z["ue"],
	}


# --- Verbrauchszeilen an der Rechnung -------------------------------------------------------


def _standorte_der_neben_abos(haupt: str) -> dict:
	"""Standort-ID → Neben-Abo, für Standorte mit eigener Rechnung."""
	zuordnung = {}
	for neben in frappe.get_all(
		"Subscription", filters={"tc_haupt_abo": haupt, "tc_abo_art": "Neben-Abo"}, fields=["name", "tc_standort_ids"]
	):
		for sid in (neben.tc_standort_ids or "").replace(",", "\n").split():
			zuordnung[sid.strip()] = neben.name
	return zuordnung


def _zeilen_fuer(abo, zeilen) -> list:
	"""Die Zeilen der Meldung, die auf die Rechnung dieses Abos gehören."""
	if abo.tc_abo_art == "Neben-Abo":
		eigene = {sid for sid, neben in _standorte_der_neben_abos(abo.tc_haupt_abo).items() if neben == abo.name}
		return [z for z in zeilen if z.standort_id in eigene]
	fremde = set(_standorte_der_neben_abos(abo.name))
	return [z for z in zeilen if z.standort_id not in fremde]


def _beschreibung(z) -> str:
	ort = z.standort_name or z.standort_id
	paket = z.paket.capitalize()
	if z.art == "Monat":
		return _("UE {0}, {1}, {2}").format(paket, ort, monatsname(z.leistungsmonat))
	text = _("{0} UE {1} aus {2}, {3}").format(z.art, paket, monatsname(z.leistungsmonat), ort)
	if z.ursprungsrechnung:
		text += ", " + _("zu Rechnung {0}").format(z.ursprungsrechnung)
	return text


def listenpreis(artikel: str, preisliste: str) -> Decimal:
	preis = frappe.db.get_value("Item Price", {"item_code": artikel, "price_list": preisliste, "selling": 1}, "price_list_rate")
	if preis is None:
		frappe.throw(_("Kein Preis für {0} in der Preisliste {1}.").format(artikel, preisliste))
	return Decimal(str(preis))


def zeilen_anhaengen(rechnung: str) -> bool:
	"""Hängt die Verbrauchszeilen an einen Rechnungsentwurf aus einem Abo. Wiederholbar: Ein zweiter
	Aufruf ändert nichts. Gibt zurück, ob etwas angehängt wurde."""
	from tc_backoffice.abo import nachlass_am

	doc = frappe.get_doc("Sales Invoice", rechnung)
	if doc.docstatus != 0:
		frappe.throw(_("Rechnung {0} ist kein Entwurf.").format(rechnung))
	if doc.get("tc_nutzungsmeldung") or not doc.get("subscription") or not doc.from_date:
		return False
	abo = frappe.get_doc("Subscription", doc.subscription)
	haupt = abo if abo.tc_abo_art != "Neben-Abo" else frappe.get_doc("Subscription", abo.tc_haupt_abo)
	monat = monat_von(doc.from_date)
	meldung = frappe.get_doc("TC Nutzungsmeldung", meldung_holen(haupt.party, monat))
	neue = []  # (Zeile der Meldung, Zeile der Rechnung, Betrag)
	for z in _zeilen_fuer(abo, meldung.zeilen):
		menge = Decimal(str(z.ue)).quantize(CENT)
		if not menge:
			continue
		artikel = PAKET_ARTIKEL[z.paket]
		liste = listenpreis(artikel, doc.selling_price_list)
		nachlass = Decimal(str(nachlass_am(haupt.name, monatsanfang(z.leistungsmonat)) or 0))
		neue.append(
			(
				z,
				{
				"item_code": artikel,
				"description": _beschreibung(z),
				"qty": float(menge),
				"uom": "UE",
				"stock_uom": "UE",
				"conversion_factor": 1,
				"price_list_rate": float(liste),
				"discount_percentage": float(nachlass),
				"rate": float(einzelpreis(liste, nachlass)),
				"tc_standort_id": z.standort_id,
				"tc_leistungsmonat": z.leistungsmonat,
				"tc_ursprungsrechnung": z.ursprungsrechnung,
				},
				zeilenbetrag(menge, einzelpreis(liste, nachlass)),
			)
		)
	# BO-12: Übersteigen die Stornos die Monatsrechnung, gehen sie je ursprünglicher Rechnung in eine Rechnungskorrektur
	gesamt = sum((cent(i.amount) for i in doc.items), Decimal(0)) + sum((b for _z, _d, b in neue), Decimal(0))
	abspalten = [(z, d) for z, d, b in neue if gesamt < 0 and b < 0 and z.ursprungsrechnung]
	for z, d, _b in neue:
		if not any(z is a for a, _ in abspalten):
			doc.append("items", d)
	datum = rechnungsdatum(monat)
	doc.set_posting_time = 1
	doc.posting_date = datum
	doc.due_date = faelligkeit(doc, abo)
	doc.set("payment_schedule", [])  # ERPNext baut den Zahlungsplan aus dem neuen Fälligkeitstag neu
	doc.tc_nutzungsmeldung = meldung.name
	doc.flags.ignore_permissions = True
	doc.save()
	from tc_backoffice.rechnungslauf import anlegen, gutschrift_anlegen

	gutschriften = [
		gutschrift_anlegen(ursprung, [d for z, d in abspalten if z.ursprungsrechnung == ursprung], doc)
		for ursprung in sorted({z.ursprungsrechnung for z, _d in abspalten})
	]
	anlegen(doc, gutschriften)  # BO-12: Stand je Abo und Monat
	if abo.tc_abo_art != "Neben-Abo":
		frappe.db.set_value("TC Nutzungsmeldung", meldung.name, {"status": "Angehängt", "rechnung": doc.name}, update_modified=False)
	return True


def faelligkeit(doc, abo=None):
	"""Fälligkeit nach der Zahlungsbedingung der Rechnung (Überweisung, Lastschrift), sonst nach dem Abo."""
	if doc.get("payment_terms_template"):
		from erpnext.accounts.party import get_due_date_from_template

		return getdate(get_due_date_from_template(doc.payment_terms_template, doc.posting_date, None))
	tage = (abo.days_until_due if abo else None) or 14
	return getdate(add_days(doc.posting_date, tage))


def rechnung_vorbereiten(doc, method=None):
	"""Hook an Sales Invoice.before_validate für Entwürfe.

	Ansprechpartner der Firma aus den Einstellungen eintragen (die XRechnung verlangt ihn). Bei
	Rechnungen aus dem Abo die Fälligkeit nach der Zahlungsbedingung des Kunden richten. Sonst lehnt
	ERPNext die Rechnung ab, wenn die Frist am Abo länger ist (etwa 14 Tage am Abo, 5 Tage bei
	Lastschrift)."""
	if doc.docstatus != 0:
		return
	if not doc.get("company_contact_person") and einstellungen().get("rechnung_kontakt"):
		doc.company_contact_person = einstellungen().rechnung_kontakt
	if not doc.get("subscription") or not doc.get("payment_terms_template") or not doc.posting_date:
		return
	soll = faelligkeit(doc)
	if not doc.due_date or getdate(doc.due_date) != soll:
		doc.due_date = soll
		doc.set("payment_schedule", [])


def erwartete_summe(rechnung: str) -> Decimal:
	"""Summe der Verbrauchszeilen nach der Cent-Regel, zum Vergleich mit der Rechnung (Prüfung in BO-12)."""
	doc = frappe.get_doc("Sales Invoice", rechnung)
	summe = Decimal(0)
	for z in doc.items:
		if z.item_code in PAKET_ARTIKEL.values():
			summe += zeilenbetrag(z.qty, einzelpreis(z.price_list_rate, z.discount_percentage))
	return summe


# --- Monatslauf -----------------------------------------------------------------------------


def monatslauf(heute=None) -> dict:
	"""Planer, täglich: ab dem 2. Werktag die Entwürfe des Vormonats ergänzen. Fortsetzbar."""
	if not dienst_aktiv("produkt"):
		return {"aus": True}
	heute = getdate(heute or nowdate())
	vormonat = monat_von(add_months(heute, -1))
	if heute < rechnungsdatum(vormonat):
		return {"warten": str(rechnungsdatum(vormonat))}
	ende = add_days(add_months(monatsanfang(vormonat), 1), -1)
	ergebnis = {"ergaenzt": 0, "fehler": 0}
	for name in frappe.get_all(
		"Sales Invoice",
		filters={"docstatus": 0, "subscription": ["is", "set"], "from_date": ["<=", ende], "tc_nutzungsmeldung": ["is", "not set"]},
		pluck="name",
		order_by="from_date asc",
	):
		try:
			if zeilen_anhaengen(name):
				ergebnis["ergaenzt"] += 1
			_festschreiben()
		except Exception:
			if not frappe.flags.in_test:
				frappe.db.rollback()
			ergebnis["fehler"] += 1
			frappe.log_error(title=f"TC Monatslauf: Rechnung {name}")
			from tc_backoffice.meldungen import raven_melden

			raven_melden(_("Monatslauf: Verbrauchszeilen für Rechnung {0} nicht angehängt.").format(name))
			_festschreiben()
	# BO-12: prüfen, buchen, verschicken; setzt auch abgebrochene Läufe fort
	from tc_backoffice.rechnungslauf import alle_fortsetzen

	ergebnis["laeufe"] = alle_fortsetzen()
	return ergebnis


def _festschreiben():
	if not frappe.flags.in_test:
		frappe.db.commit()
