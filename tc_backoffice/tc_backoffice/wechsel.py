"""BO-10: Paketwunsch, Laufzeitende und Nur-Lese-Zugang zwischen Abo und Produkt.

Die Wechselregel (Upgrade sofort, Downgrade mit Frist, im Jahresvertrag nicht vor dem Laufzeitende)
lebt nur im Produkt. ERPNext gibt den Wunsch weiter, holt Paket und Stichtag zurück und trägt
sie am Haupt-Abo ein (Tabelle „Paketstände“). Die Monatsrechnung fragt paket_am(abo, tag).

Einschränkungen tragen immer einen Grund. Vertragsende hat Vorrang: Eine Zahlung hebt nur eine
Einschränkung wegen Zahlungsverzug auf. Jede Einschränkung steht im Verlauf „TC Einschraenkung“.
"""

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from tc_backoffice import produkt
from tc_backoffice.produkt import NACH_ERFOLG, ProduktFehler, kundennummer

PAKETE = ("Basic", "Premium", "Ultra")
HAUPT, NEBEN = "Haupt-Abo", "Neben-Abo"
JAHR = "Jahr"
FELD_STAENDE = "tc_paketstaende"
ZAHLUNGSVERZUG, VERTRAGSENDE = "zahlungsverzug", "vertragsende"
GRUENDE = (ZAHLUNGSVERZUG, VERTRAGSENDE)

# Wer einen Paketwunsch erfasst: Support (bis zur Selbstbedienung im Produkt) und Geschäftsführung
WUNSCH_ROLLEN = ("TC Onboarding Support", "TC Geschäftsführung", "System Manager")
# Einschränken und von Hand aufheben nur mit Freigabe eines Gründers
GRUENDER_ROLLEN = ("TC Geschäftsführung",)


def _abo_felder_da() -> bool:
	return frappe.get_meta("Subscription").has_field("tc_paket")


def _haupt_abo(abo: str):
	doc = frappe.get_doc("Subscription", abo)
	if doc.get("tc_abo_art") == NEBEN and doc.get("tc_haupt_abo"):
		doc = frappe.get_doc("Subscription", doc.tc_haupt_abo)
	return doc


def haupt_abo_des_kunden(kunde: str) -> str | None:
	if not _abo_felder_da():
		return None
	return frappe.db.get_value(
		"Subscription",
		{"party_type": "Customer", "party": kunde, "tc_abo_art": HAUPT, "status": ["not in", ["Cancelled", "Completed"]]},
		"name",
		order_by="creation desc",
	)


def _nummer(kunde: str) -> str:
	nummer = kundennummer(kunde)
	if not nummer:
		frappe.throw(_("Kunde {0} hat keine Kundennummer.").format(kunde))
	return nummer


# --- Paketwunsch ---------------------------------------------------------------------------


@frappe.whitelist()
def paket_wuenschen(abo: str, paket: str, eingang: str | None = None) -> str:
	"""Gibt einen Paketwunsch ans Produkt. Das Produkt entscheidet über Art und Stichtag."""
	frappe.only_for(WUNSCH_ROLLEN)
	if paket not in PAKETE:
		frappe.throw(_("Unbekanntes Paket: {0}").format(paket))
	haupt = _haupt_abo(abo)
	if haupt.party_type != "Customer":
		frappe.throw(_("Das Abo gehört zu keinem Kunden."))
	return wunsch_weitergeben(haupt.party, paket, eingang, abo=haupt.name)


def wunsch_weitergeben(kunde: str, paket: str, eingang=None, abo: str | None = None) -> str:
	tag = getdate(eingang or nowdate())
	if tag > getdate(nowdate()):
		frappe.throw(_("Der Eingang des Wunsches liegt in der Zukunft."))
	nummer = _nummer(kunde)
	return produkt.auftrag_anlegen(
		"paketwechsel",
		nummer,
		{"kundennummer": nummer, "abo": abo, "daten": {"paket": paket.lower(), "eingang": tag.isoformat()}},
		kunde=kunde,
	)


def _wechsel_bestaetigt(auftrag, antwort: dict):
	import json

	abo = json.loads(auftrag.nutzlast or "{}").get("abo")
	if abo and frappe.db.exists("Subscription", abo):
		text = _("Paketwunsch {0}: {1} ab {2}").format(antwort.get("paket"), antwort.get("art"), antwort.get("ab"))
		if antwort.get("vorgemerkt"):
			text += " " + _("(vorgemerkt bis nach dem Laufzeitende)")
		frappe.get_doc("Subscription", abo).add_comment("Info", text)
	_auffrischen(auftrag.kundennummer)


NACH_ERFOLG["paketwechsel"] = _wechsel_bestaetigt


def _auffrischen(nummer: str):
	"""Stand des Mandanten sofort holen. Scheitert das, holt ihn der nächste Abgleich."""
	from tc_backoffice.abgleich import einzeln

	try:
		einzeln(nummer)
	except ProduktFehler:
		pass


def abo_nachziehen(status):
	"""Hook an TC Mandantenstatus: Paket, Stichtag und vorgemerkten Wechsel am Haupt-Abo eintragen.

	Vergangene Stände bleiben (die Rechnung braucht sie), künftige ersetzt immer der Stand des Produkts.
	"""
	if not status.kunde or not status.paket:
		return
	abo = haupt_abo_des_kunden(status.kunde)
	if not abo:
		return
	heute = getdate(nowdate())
	alt = [
		(r.paket, getdate(r.ab), int(r.vorgemerkt or 0))
		for r in frappe.get_all(
			"TC Abo Paketstand",
			filters={"parent": abo, "parenttype": "Subscription", "parentfield": FELD_STAENDE},
			fields=["paket", "ab", "vorgemerkt"],
			order_by="ab asc, idx asc",
		)
	]
	neu = [r for r in alt if r[1] <= heute]
	aktuell = (status.paket.capitalize(), getdate(status.paket_seit or heute), 0)
	if not any(r[0] == aktuell[0] and r[1] == aktuell[1] for r in neu):
		neu.append(aktuell)
	if status.naechstes_paket and status.naechstes_ab:
		ab = getdate(status.naechstes_ab)
		vorgemerkt = int(bool(status.laufzeit_ende and ab > getdate(status.laufzeit_ende)))
		neu.append((status.naechstes_paket.capitalize(), ab, vorgemerkt))
	neu.sort(key=lambda r: r[1])
	if neu != alt:
		frappe.db.delete("TC Abo Paketstand", {"parent": abo, "parenttype": "Subscription", "parentfield": FELD_STAENDE})
		for i, (paket, ab, vorgemerkt) in enumerate(neu, 1):
			zeile = frappe.get_doc(
				{
					"doctype": "TC Abo Paketstand",
					"parent": abo,
					"parenttype": "Subscription",
					"parentfield": FELD_STAENDE,
					"idx": i,
					"paket": paket,
					"ab": ab,
					"vorgemerkt": vorgemerkt,
				}
			)
			zeile.db_insert()
	# Gültiges Paket am Haupt-Abo und an seinen Neben-Abos
	if frappe.db.get_value("Subscription", abo, "tc_paket") != aktuell[0]:
		frappe.db.set_value("Subscription", abo, "tc_paket", aktuell[0])
	for neben in frappe.get_all("Subscription", filters={"tc_haupt_abo": abo}, pluck="name"):
		if frappe.db.get_value("Subscription", neben, "tc_paket") != aktuell[0]:
			frappe.db.set_value("Subscription", neben, "tc_paket", aktuell[0])


def paket_am(abo: str, tag) -> str | None:
	"""Paket, das an diesem Tag galt (Neben-Abos folgen ihrem Haupt-Abo)."""
	haupt = _haupt_abo(abo)
	tag = getdate(tag)
	staende = [s for s in haupt.get(FELD_STAENDE) or [] if getdate(s.ab) <= tag]
	if staende:
		return max(staende, key=lambda s: (getdate(s.ab), s.idx)).paket
	return haupt.get("tc_paket")


# --- Laufzeitende ---------------------------------------------------------------------------


def laufzeit_ende(abo) -> str | None:
	"""Laufzeitende fürs Produkt: nur im Jahresvertrag, sonst keines."""
	if abo.get("tc_laufzeit") == JAHR and abo.get("tc_laufzeitende"):
		return getdate(abo.tc_laufzeitende).isoformat()
	return None


def abo_geaendert(doc, method=None):
	"""Hook an Subscription.on_update: geändertes Laufzeitende sofort ans Produkt."""
	if doc.get("tc_abo_art") != HAUPT or doc.party_type != "Customer":
		return
	ende = laufzeit_ende(doc)
	vorher = doc.get_doc_before_save()
	if vorher is not None and laufzeit_ende(vorher) == ende:
		return
	if vorher is None and ende is None:
		return
	# Ohne Mandant im Produkt bringt die Anlage das Laufzeitende mit (produkt.mandant_anlegen)
	if not frappe.db.get_value("Customer", doc.party, "tc_mandant_id"):
		return
	nummer = kundennummer(doc.party)
	if nummer:
		produkt.auftrag_anlegen("laufzeit", nummer, {"kundennummer": nummer, "daten": {"laufzeit_ende": ende}}, kunde=doc.party)


def laufzeiten_abgleichen():
	"""Planer, stündlich: Laufzeitende am Abo gegen den Stand im Produkt. Fängt Änderungen ohne
	Speichern des Abos ab, etwa die automatische Verlängerung der Jahresverträge (BO-07)."""
	if not _abo_felder_da():
		return
	for s in frappe.get_all("TC Mandantenstatus", filters={"kunde": ["is", "set"]}, fields=["kunde", "kundennummer", "laufzeit_ende"]):
		abo = haupt_abo_des_kunden(s.kunde)
		if not abo:
			continue
		ende = laufzeit_ende(frappe.get_doc("Subscription", abo))
		if ende != (getdate(s.laufzeit_ende).isoformat() if s.laufzeit_ende else None):
			produkt.auftrag_anlegen("laufzeit", s.kundennummer, {"kundennummer": s.kundennummer, "daten": {"laufzeit_ende": ende}}, kunde=s.kunde)
	produkt._festschreiben()


def laufzeit_ende_des_kunden(kunde: str) -> str | None:
	abo = haupt_abo_des_kunden(kunde)
	return laufzeit_ende(frappe.get_doc("Subscription", abo)) if abo else None


# --- Nur-Lese-Zugang ------------------------------------------------------------------------


def _zustand(nummer: str) -> tuple[str | None, str | None]:
	return frappe.db.get_value("TC Mandantenstatus", nummer, ["zustand", "grund"]) or (None, None)


def _verlauf(kunde, nummer, aktion, grund, anlass, auftrag) -> str:
	return (
		frappe.get_doc(
			{
				"doctype": "TC Einschraenkung",
				"kunde": kunde,
				"kundennummer": nummer,
				"aktion": aktion,
				"grund": grund,
				"ausgeloest_von": frappe.session.user,
				"anlass": anlass,
				"auftrag": auftrag,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def einschraenken(kunde: str, grund: str, anlass: str = "") -> str:
	"""Nur-Lese-Zugang setzen. Ohne Rechteprüfung: Aufrufer sind Planer oder die geprüfte Schnittstelle unten."""
	if grund not in GRUENDE:
		frappe.throw(_("Unbekannter Grund: {0}").format(grund))
	nummer = _nummer(kunde)
	auftrag = produkt.auftrag_anlegen(
		"einschraenkung", nummer, {"kundennummer": nummer, "daten": {"zustand": "nur_lesen", "grund": grund}}, kunde=kunde
	)
	_verlauf(kunde, nummer, "Einschränken", grund, anlass, auftrag)
	return auftrag


def aufheben(kunde: str, grund: str, anlass: str = "") -> str | None:
	"""Nur-Lese-Zugang aufheben. Nach Vertragsende hebt nichts außer dem Grund Vertragsende selbst auf."""
	if grund not in GRUENDE:
		frappe.throw(_("Unbekannter Grund: {0}").format(grund))
	nummer = _nummer(kunde)
	zustand, aktiver_grund = _zustand(nummer)
	if zustand == "nur_lesen" and aktiver_grund == VERTRAGSENDE and grund != VERTRAGSENDE:
		frappe.throw(_("Der Kunde ist nach dem Vertragsende eingeschränkt. Eine Zahlung hebt das nicht auf."))
	auftrag = produkt.auftrag_anlegen(
		"einschraenkung", nummer, {"kundennummer": nummer, "daten": {"zustand": "aktiv", "grund": grund}}, kunde=kunde
	)
	_verlauf(kunde, nummer, "Aufheben", grund, anlass, auftrag)
	return auftrag


@frappe.whitelist()
def einschraenkung_setzen(kunde: str, grund: str, anlass: str = "") -> str:
	"""Knopf am Kunden: nur mit Freigabe eines Gründers."""
	frappe.only_for(GRUENDER_ROLLEN)
	return einschraenken(kunde, grund, anlass)


@frappe.whitelist()
def einschraenkung_aufheben(kunde: str, grund: str, anlass: str = "") -> str | None:
	frappe.only_for(GRUENDER_ROLLEN)
	return aufheben(kunde, grund, anlass)


def _einschraenkung_bestaetigt(auftrag, antwort: dict):
	if antwort.get("kundennummer"):
		from tc_backoffice.abgleich import uebernehmen

		uebernehmen(antwort)


NACH_ERFOLG["einschraenkung"] = _einschraenkung_bestaetigt
NACH_ERFOLG["laufzeit"] = _einschraenkung_bestaetigt  # Antwort ist ebenfalls der Mandant


def zahlung_gebucht(doc, method=None):
	"""Hook an Payment Entry.on_submit: Zahlungsverzug aufheben, wenn nichts mehr überfällig ist."""
	if doc.payment_type != "Receive" or doc.party_type != "Customer":
		return
	nummer = kundennummer(doc.party)
	if not nummer:
		return
	zustand, grund = _zustand(nummer)
	if zustand != "nur_lesen" or grund != ZAHLUNGSVERZUG:
		return
	if ueberfaellig(doc.party):
		return
	aufheben(doc.party, ZAHLUNGSVERZUG, _("Zahlung {0} gebucht").format(doc.name))


def ueberfaellig(kunde: str) -> bool:
	return bool(
		frappe.db.exists(
			"Sales Invoice",
			{"customer": kunde, "docstatus": 1, "outstanding_amount": [">", 0], "due_date": ["<", nowdate()]},
		)
	)


def vertragsende_pruefen(heute=None):
	"""Planer, täglich: Nach dem Vertragsende (Tag nach „Kündigung zum“) wird der Zugang nur lesend."""
	if not _abo_felder_da():
		return
	heute = getdate(heute or nowdate())
	for abo in frappe.get_all(
		"Subscription",
		filters={"party_type": "Customer", "tc_abo_art": HAUPT, "tc_kuendigung_zum": ["<", heute]},
		fields=["name", "party", "tc_kuendigung_zum"],
	):
		if frappe.db.exists("TC Einschraenkung", {"kunde": abo.party, "aktion": "Einschränken", "grund": VERTRAGSENDE}):
			continue
		if not kundennummer(abo.party):
			continue
		einschraenken(abo.party, VERTRAGSENDE, _("Vertragsende {0} (Abo {1})").format(abo.tc_kuendigung_zum, abo.name))
	produkt._festschreiben()
