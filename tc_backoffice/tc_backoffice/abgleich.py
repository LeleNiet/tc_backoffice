"""BO-09: Abgleich mit dem Produkt in den DocType „TC Mandantenstatus“.

- Alle fünf Minuten ein Aufruf GET /aenderungen?seit=<bis des letzten Laufs> für alle Mandanten.
- Einmal am Tag derselbe Aufruf ohne „seit“: alle Mandanten. So holt das Backoffice auch eine Änderung nach,
  die ein Lauf verpasst hat (Uhren, Abbruch zwischen Lesen und Schreiben).
- Beim Öffnen eines Kunden zusätzlich GET /mandanten/{kundennummer} (höchstens einmal je Minute) und
  GET /mandanten/{kundennummer}/ki (Smart für diesen Träger).
- Geschrieben wird nur, was sich geändert hat. Danach ein Herzschlag an Uptime Kuma.
- Einmal am Tag ein Tagesstand je Kunde für das Dashboard „Nutzung“ in Insights.
"""

import frappe
from frappe.utils import add_to_date, get_datetime, getdate, now_datetime, nowdate

from tc_backoffice.produkt import ProduktFehler, aufruf
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import dienst_aktiv

ZEIGER = "tc_abgleich_bis"
FELDER = [
	"kurzname",
	"mandant_id",
	"zustand",
	"grund",
	"laufzeit_ende",
	"einrichtung_stand",
	"einrichtung_schritt",
	"einladung",
	"erste_ue_am",
	"paket",
	"paket_seit",
	"naechstes_paket",
	"naechstes_ab",
	"mitarbeitende",
	"teilnehmende",
	"standorte_anzahl",
	"geaendert_am",
]


def _datum(wert):
	return getdate(wert) if wert else None


def _zeit(wert):
	"""ISO-Zeit des Produkts (UTC) als naive Zeit für die Datenbank."""
	if not wert:
		return None
	zeit = get_datetime(str(wert).replace("Z", "+00:00"))
	return zeit.replace(tzinfo=None) if zeit.tzinfo else zeit


def werte(m: dict) -> dict:
	"""Antwort des Produkts → Felder des Mandantenstatus."""
	einrichtung = m.get("einrichtung") or {}
	paket = m.get("paket") or {}
	naechstes = paket.get("naechstes") or {}
	zahlen = m.get("zahlen") or {}
	return {
		"traeger_name": m.get("name"),
		"kurzname": m.get("kurzname"),
		"mandant_id": m.get("mandant_id"),
		"zustand": m.get("zustand"),
		"grund": m.get("grund") or None,
		"laufzeit_ende": _datum(m.get("laufzeit_ende")),
		"einrichtung_stand": einrichtung.get("stand"),
		"einrichtung_schritt": einrichtung.get("schritt"),
		"einladung": einrichtung.get("einladung"),
		"erste_ue_am": _datum(einrichtung.get("erste_ue_am")),
		"paket": paket.get("aktuell"),
		"paket_seit": _datum(paket.get("seit")),
		"naechstes_paket": naechstes.get("paket"),
		"naechstes_ab": _datum(naechstes.get("ab")),
		"mitarbeitende": int(zahlen.get("mitarbeitende") or 0),
		"teilnehmende": int(zahlen.get("teilnehmende") or 0),
		"standorte_anzahl": int(zahlen.get("standorte") or 0),
		"geaendert_am": _zeit(m.get("geaendert_am")),
	}


def _gleich(alt, neu) -> bool:
	if alt in (None, "") and neu in (None, ""):
		return True
	if hasattr(neu, "isoformat") and alt:
		return str(alt)[:19] == str(neu)[:19]
	return alt == neu


def kunde_zur_nummer(nummer: str) -> str | None:
	return frappe.db.get_value(
		"Party Account", {"parenttype": "Customer", "debtor_creditor_number": nummer}, "parent"
	)


def uebernehmen(m: dict) -> bool:
	"""Schreibt einen Mandanten. Gibt zurück, ob etwas geschrieben wurde."""
	nummer = m["kundennummer"]
	neu = werte(m)
	standorte = [
		{"standort_id": s.get("id"), "standort_name": s.get("name"), "aktiv": int(bool(s.get("aktiv", True)))}
		for s in m.get("standorte") or []
	]
	if frappe.db.exists("TC Mandantenstatus", nummer):
		doc = frappe.get_doc("TC Mandantenstatus", nummer)
		alt_standorte = [{"standort_id": s.standort_id, "standort_name": s.standort_name, "aktiv": s.aktiv} for s in doc.standorte]
		kunde = doc.kunde or kunde_zur_nummer(nummer)
		if all(_gleich(doc.get(f), neu[f]) for f in FELDER) and alt_standorte == standorte and kunde == doc.kunde:
			return False
	else:
		doc = frappe.new_doc("TC Mandantenstatus")
		doc.kundennummer = nummer
		kunde = kunde_zur_nummer(nummer)
	doc.update(neu)
	doc.kunde = kunde
	doc.set("standorte", standorte)
	doc.abgeglichen_am = now_datetime()
	doc.flags.ignore_permissions = True
	doc.save()
	return True


def vollabgleich() -> dict:
	"""Planer, täglich: alle Mandanten, nicht nur die seit dem letzten Lauf geänderten."""
	return abgleichen(alles=True)


def abgleichen(alles: bool = False) -> dict:
	"""Planer, alle fünf Minuten: alle Änderungen seit dem letzten Lauf in einem Aufruf."""
	if not dienst_aktiv("produkt"):
		return {"aus": True}
	seit = None if alles else frappe.db.get_default(ZEIGER)
	try:
		_status, antwort = aufruf("GET", "/aenderungen", params={"seit": seit} if seit else None)
	except ProduktFehler as e:
		from tc_backoffice.meldungen import herzschlag

		herzschlag("down", f"Abgleich: {e.kennung}")
		frappe.log_error(title="TC Abgleich mit dem Produkt fehlgeschlagen", message=str(e))
		return {"fehler": e.kennung}
	geschrieben = 0
	for m in antwort.get("mandanten") or []:
		if uebernehmen(m):
			geschrieben += 1
	frappe.db.set_default(ZEIGER, antwort.get("bis"))
	_festschreiben()
	from tc_backoffice.meldungen import herzschlag

	herzschlag("up", f"Abgleich: {geschrieben} geändert")
	return {"gelesen": len(antwort.get("mandanten") or []), "geschrieben": geschrieben}


def einzeln(nummer: str) -> bool:
	_status, m = aufruf("GET", f"/mandanten/{nummer}")
	return uebernehmen(m)


def kunde_geoeffnet(doc, method=None):
	"""Hook an Customer.onload: Stand dieses Mandanten auffrischen, höchstens einmal je Minute, nie störend."""
	if not dienst_aktiv("produkt"):
		return
	from tc_backoffice.produkt import kundennummer

	nummer = kundennummer(doc.name)
	if not nummer:
		return
	zuletzt = frappe.db.get_value("TC Mandantenstatus", nummer, "abgeglichen_am")
	if zuletzt and get_datetime(zuletzt) > add_to_date(now_datetime(), minutes=-1):
		return
	try:
		einzeln(nummer)
		if doc.get("tc_mandant_id"):
			from tc_backoffice.plattform import ki_traeger_abholen

			# Das geöffnete Formular zeigt sofort den Stand des Produkts
			doc.update(ki_traeger_abholen(doc.name, nummer) or {})
	except ProduktFehler:
		return
	# Das Öffnen ist ein lesender Aufruf, den Frappe sonst nicht festschreibt
	_festschreiben()


def tagesstand():
	"""Planer, täglich: ein Stand je Kunde. Nur anhängen, nie ändern."""
	heute = nowdate()
	for s in frappe.get_all(
		"TC Mandantenstatus",
		fields=["kunde", "kundennummer", "zustand", "paket", "mitarbeitende", "teilnehmende", "standorte_anzahl"],
	):
		name = f"{s.kundennummer}-{heute}"
		if frappe.db.exists("TC Tagesstand", name):
			continue
		frappe.get_doc({"doctype": "TC Tagesstand", "datum": heute, **s}).insert(ignore_permissions=True)
	_festschreiben()


def _festschreiben():
	"""Commit nach jedem Schritt im Planer; in Tests bleibt alles in der Transaktion des Tests."""
	if not frappe.flags.in_test:
		frappe.db.commit()
