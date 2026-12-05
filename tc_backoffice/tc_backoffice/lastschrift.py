"""BO-16: SEPA-Lastschrift über die Merchant API von Revolut. Plan, „Zahlung und Mahnung“ und
„Eingehende Meldungen“.

Ablauf (nach der Beschreibung von Revolut, ohne Testzugang gebaut; geprüft nur gegen die Attrappe):
1. Der Kunde bekommt einen Link auf die Mandatsseite (/lastschrift). Dort öffnet er das Fenster von
   Revolut, gibt seine IBAN ein und erteilt das Mandat. Revolut erteilt das Mandat über einen ersten
   Einzug (Betrag aus den Einstellungen) und speichert das Zahlungsmittel für spätere Einzüge.
2. Meldet Revolut den Beginn der Zahlung, steht die Mandatsreferenz fest: Das Mandat kommt ins
   Verzeichnis („Erteilt“) und der Kunde bekommt die Bestätigung. Nach dem Eingang ist das Mandat
   „Aktiv“, der Kunde zahlt per Lastschrift und der erste Betrag wird erstattet.
3. Jede Rechnung mit Lastschrift ist die Ankündigung (Betrag, Einzugstag, Mandatsreferenz,
   Gläubiger-ID; BO-06). Eingezogen wird am Einzugstag, frühestens zwei Kalendertage nach dem
   Versand der Rechnung.
4. Meldungen von Revolut gelten nie allein: Signatur (HMAC SHA-256 über Zeitstempel und Inhalt,
   höchstens fünf Minuten alt), dann wird der Stand bei Revolut nachgelesen, und jede Meldung wird
   nur einmal verarbeitet. Eingang bucht die Zahlung; Fehlschlag oder Rückgabe öffnet die Rechnung
   wieder und meldet es in Raven.

Schlüssel der API und Geheimnis der Meldungen liegen nie im Repository und nie in der Datenbank
(geheimnis.lesen: REVOLUT_MERCHANT_SCHLUESSEL, REVOLUT_MELDUNG_GEHEIMNIS).
"""

import hashlib
import hmac
import json
import secrets
import time
from decimal import ROUND_HALF_UP, Decimal

import frappe
import requests
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, add_months, cint, get_url, getdate, now_datetime, today

from tc_backoffice import geheimnis
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import (
	dienst_aktiv,
	einstellungen,
)

ZEITLIMIT = 20
TOLERANZ_MS = 5 * 60 * 1000
MINDEST_VORLAUF = 2  # Kalendertage zwischen Ankündigung und Einzug (SEPA-Regelwerk, Plan)
CENT = Decimal("0.01")
# Merchant API von Revolut: alle Pfade an dieser einen Stelle.
PFADE = {
	"auftrag_anlegen": ("POST", "/orders"),
	"auftrag_lesen": ("GET", "/orders/{id}"),
	"bezahlen": ("POST", "/orders/{id}/payments"),
	"erstatten": ("POST", "/orders/{id}/refund"),
	"streitfall_lesen": ("GET", "/disputes/{id}"),
}
KOPF_SIGNATUR = "Revolut-Signature"
KOPF_ZEIT = "Revolut-Request-Timestamp"
ERFOLG = "completed"
GESCHEITERT = {"cancelled", "failed", "declined"}
GEWONNEN = {"won"}

# Status
ANGEFRAGT, ERTEILT, AKTIV = "Angefragt", "Erteilt", "Aktiv"
MANDAT_FEHLGESCHLAGEN, WIDERRUFEN, ERSETZT = "Fehlgeschlagen", "Widerrufen", "Ersetzt"
GEPLANT, AUSGELOEST, EINGEGANGEN = "Geplant", "Ausgelöst", "Eingegangen"
FEHLGESCHLAGEN, ZURUECKGEGEBEN = "Fehlgeschlagen", "Zurückgegeben"
LINK_ROLLEN = ("TC Buchhaltung", "TC Geschäftsführung", "TC Onboarding Support", "System Manager")
WIDERRUF_ROLLEN = ("TC Buchhaltung", "TC Geschäftsführung", "System Manager")


class MerchantFehler(Exception):
	def __init__(self, status: int, meldung: str):
		super().__init__(f"{status} {meldung}")
		self.status, self.meldung = status, meldung

	@property
	def voruebergehend(self) -> bool:
		return self.status == 0 or self.status >= 500 or self.status == 429


# --- Geld ---------------------------------------------------------------------------------------


def cent(betrag) -> int:
	"""Betrag in Cent für Revolut (kleinste Einheit), kaufmännisch gerundet."""
	return int((Decimal(str(betrag or 0)).quantize(CENT, ROUND_HALF_UP) * 100).to_integral_value())


def gebuehr(betrag, e=None) -> Decimal:
	"""Gebühr je Einzug nach Tarif (Grow: 0,6 %, höchstens 5 €, plus 0,20 €), Cent-genau."""
	e = e or einstellungen()
	prozent = (Decimal(str(betrag)) * Decimal(str(e.lastschrift_gebuehr_prozent or 0)) / 100).quantize(
		CENT, ROUND_HALF_UP
	)
	hoechstens = Decimal(str(e.lastschrift_gebuehr_hoechstens or 0)).quantize(CENT)
	if hoechstens:
		prozent = min(prozent, hoechstens)
	return prozent + Decimal(str(e.lastschrift_gebuehr_fest or 0)).quantize(CENT)


# --- Merchant API -------------------------------------------------------------------------------


def merchant(art: str, kennung: str | None = None, daten: dict | None = None) -> dict:
	"""Ein Aufruf an die Merchant API. Gibt JSON zurück, wirft MerchantFehler."""
	e = einstellungen()
	basis = (e.get("revolut_merchant_url") or "").rstrip("/")
	if not basis.startswith("https://"):
		raise MerchantFehler(0, "Adresse der Merchant API fehlt oder ist nicht https")
	schluessel = geheimnis.lesen("revolut_merchant_schluessel")
	if not schluessel:
		raise MerchantFehler(0, "Schlüssel der Merchant API fehlt im Container")
	methode, muster = PFADE[art]
	pfad = muster.format(id=_kennung(kennung)) if "{id}" in muster else muster
	start, status, fehler = time.monotonic(), 0, ""
	try:
		antwort = requests.request(
			methode,
			basis + pfad,
			json=daten if methode == "POST" else None,
			headers={
				"Authorization": f"Bearer {schluessel}",
				"Revolut-Api-Version": e.get("revolut_api_version") or "2026-10-06",
				"Accept": "application/json",
			},
			timeout=ZEITLIMIT,
		)
		status = antwort.status_code
		if status >= 400:
			fehler = f"HTTP {status}"
			raise MerchantFehler(status, fehler)
		try:
			return antwort.json() if antwort.content else {}
		except ValueError:
			fehler = "keine JSON-Antwort"
			raise MerchantFehler(status, fehler) from None
	except requests.RequestException as f:
		fehler = type(f).__name__
		raise MerchantFehler(0, fehler) from None
	finally:
		_protokoll(methode, muster, status, int((time.monotonic() - start) * 1000), fehler)


def _kennung(kennung) -> str:
	"""Kennungen von Revolut sind UUIDs; alles andere wird nicht in eine Adresse eingesetzt."""
	text = str(kennung or "")
	if not text or not all(c.isalnum() or c == "-" for c in text) or len(text) > 64:
		raise MerchantFehler(0, "ungültige Kennung")
	return text


def _protokoll(methode, pfad, status, dauer, fehler):
	"""Aufruf ohne Inhalte, ohne Kennungen und ohne Personendaten."""
	try:
		frappe.get_doc(
			{
				"doctype": "TC Schnittstellenprotokoll",
				"methode": methode,
				"pfad": f"revolut-merchant {pfad}"[:140],
				"status_code": status,
				"dauer_ms": dauer,
				"fehler": (fehler or "")[:140],
			}
		).insert(ignore_permissions=True)
	except Exception:
		frappe.log_error(title="TC Schnittstellenprotokoll nicht geschrieben")


def _zahlungen(auftrag: dict) -> list[dict]:
	return [z for z in auftrag.get("payments") or [] if isinstance(z, dict)]


def _zahlungsmittel(auftrag: dict) -> dict:
	"""Zahlungsmittel der jüngsten Zahlung mit Mandatsreferenz."""
	for zahlung in reversed(_zahlungen(auftrag)):
		mittel = zahlung.get("payment_method") or {}
		if mittel.get("mandate_reference"):
			return mittel
	return {}


def _gescheitert(auftrag: dict) -> str | None:
	"""Grund, wenn der Auftrag endgültig gescheitert ist; sonst None."""
	if auftrag.get("state") == ERFOLG:
		return None
	zahlungen = _zahlungen(auftrag)
	letzte = zahlungen[-1] if zahlungen else {}
	if auftrag.get("state") in GESCHEITERT or letzte.get("state") in GESCHEITERT:
		return letzte.get("decline_reason") or auftrag.get("state") or letzte.get("state")
	return None


# --- Signatur der Meldungen ---------------------------------------------------------------------


def signatur_stimmt(roh: bytes, zeitstempel: str | None, signaturen: str | None, jetzt_ms: int | None = None) -> bool:
	"""HMAC SHA-256 über „v1.{Zeitstempel}.{Inhalt}“, Zeitstempel (ms) höchstens fünf Minuten alt.

	Ohne eingerichtetes Geheimnis wird jede Meldung abgewiesen.
	"""
	geheim = geheimnis.lesen("revolut_meldung_geheimnis")
	if not geheim or not zeitstempel or not signaturen or not str(zeitstempel).isdigit():
		return False
	jetzt_ms = jetzt_ms if jetzt_ms is not None else int(time.time() * 1000)
	if abs(jetzt_ms - int(zeitstempel)) > TOLERANZ_MS:
		return False
	soll = "v1=" + hmac.new(geheim.encode(), b"v1." + str(zeitstempel).encode() + b"." + roh, hashlib.sha256).hexdigest()
	return any(hmac.compare_digest(soll.encode(), s.strip().encode()) for s in signaturen.split(","))


# --- Mandat: Link und Seite ---------------------------------------------------------------------


def aktives_mandat(kunde: str) -> str | None:
	return frappe.db.get_value("TC Lastschriftmandat", {"kunde": kunde, "status": AKTIV}, "name")


def _email_des_kunden(kunde: str) -> str | None:
	mail = frappe.db.get_value("Customer", kunde, "email_id")
	if not mail:
		vertrag = frappe.db.get_value("Customer", kunde, "tc_vertrag") if frappe.get_meta("Customer").has_field("tc_vertrag") else None
		mail = frappe.db.get_value("TC Vertrag", vertrag, "unterzeichner_email") if vertrag else None
	return mail


def link_url(mandat) -> str:
	return get_url(f"/lastschrift?schluessel={mandat.link_schluessel}")


@frappe.whitelist(methods=["POST"])
def mandat_link_senden(kunde: str, email: str | None = None) -> str:
	"""Knopf am Kunden: Link zur Mandatsseite schicken. Gibt den Namen des Mandats zurück."""
	frappe.only_for(LINK_ROLLEN)
	frappe.has_permission("Customer", "read", kunde, throw=True)
	return link_senden(kunde, email)


def link_senden(kunde: str, email: str | None = None) -> str:
	if not dienst_aktiv("revolut_lastschrift"):
		frappe.throw(_("Die Lastschrift über Revolut ist in den Einstellungen ausgeschaltet."))
	email = (email or _email_des_kunden(kunde) or "").strip()
	if not frappe.utils.validate_email_address(email):
		frappe.throw(_("Für den Link zum Mandat fehlt eine gültige E-Mail-Adresse."))
	e = einstellungen()
	offen = frappe.db.get_value("TC Lastschriftmandat", {"kunde": kunde, "status": ANGEFRAGT}, "name")
	mandat = frappe.get_doc("TC Lastschriftmandat", offen) if offen else frappe.new_doc("TC Lastschriftmandat")
	mandat.update(
		{
			"kunde": kunde,
			"status": ANGEFRAGT,
			"email": email,
			"glaeubiger_id": e.glaeubiger_id,
			"link_schluessel": mandat.link_schluessel or secrets.token_urlsafe(32),
			"link_gueltig_bis": add_days(today(), cint(e.mandat_link_gueltig_tage) or 30),
		}
	)
	mandat.flags.ignore_permissions = True
	mandat.save()
	frappe.sendmail(
		recipients=[email],
		sender=e.rechnung_absender,
		subject=_("SEPA-Lastschrift für Ihre Rechnungen einrichten"),
		message=_(
			"<p>Guten Tag,</p><p>über den folgenden Link erteilen Sie uns ein SEPA-Lastschriftmandat für Ihre "
			"Rechnungen. Sie geben Ihre IBAN im Fenster unseres Zahlungsdienstleisters Revolut ein.</p>"
			'<p><a href="{0}">{0}</a></p><p>Der Link gilt bis {1}.</p><p>Mit freundlichen Grüßen<br>{2}</p>'
		).format(link_url(mandat), frappe.format(mandat.link_gueltig_bis, "Date"), _empfaenger()),
		reference_doctype="TC Lastschriftmandat",
		reference_name=mandat.name,
		delayed=True,
	)
	frappe.get_doc("Customer", kunde).add_comment("Info", _("Link zum Lastschriftmandat an {0} geschickt.").format(email))
	return mandat.name


def nach_unterschrift(kunde: str, email: str | None = None):
	"""Aus BO-14: Nach der Unterschrift bekommt der Kunde den Link, wenn Schalter und Einstellung an sind."""
	if not (dienst_aktiv("revolut_lastschrift") and einstellungen().get("mandat_link_nach_unterschrift")):
		return
	if aktives_mandat(kunde):
		return
	try:
		link_senden(kunde, email)
	except Exception:
		frappe.log_error(title="TC Link zum Lastschriftmandat nicht versendet")


def mandat_zum_link(schluessel: str | None):
	"""Für die Mandatsseite: das Mandat zum Link oder None (unbekannt oder abgelaufen)."""
	if not schluessel or len(schluessel) > 100:
		return None
	name = frappe.db.get_value("TC Lastschriftmandat", {"link_schluessel": schluessel}, "name")
	if not name:
		return None
	mandat = frappe.get_doc("TC Lastschriftmandat", name)
	if mandat.link_gueltig_bis and getdate(mandat.link_gueltig_bis) < getdate(today()):
		return None
	return mandat


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60 * 60)
def mandat_auftrag(schluessel: str) -> dict:
	"""Mandatsseite: Auftrag bei Revolut anlegen; gibt das öffentliche Token für das Fenster zurück."""
	if not dienst_aktiv("revolut_lastschrift"):
		frappe.throw(_("Die Lastschrift ist derzeit nicht verfügbar."))
	mandat = mandat_zum_link(schluessel)
	if not mandat or mandat.status not in (ANGEFRAGT, MANDAT_FEHLGESCHLAGEN):
		frappe.throw(_("Der Link ist ungültig oder abgelaufen."), frappe.PermissionError)
	vorher = frappe.session.user
	frappe.set_user("Administrator")
	try:
		return {"token": _mandat_auftrag(mandat)}
	finally:
		frappe.set_user(vorher)


def _mandat_auftrag(mandat) -> str:
	if mandat.revolut_auftrag:
		auftrag = merchant("auftrag_lesen", mandat.revolut_auftrag)
		if auftrag.get("state") == "pending" and auftrag.get("token"):
			return auftrag["token"]
	kunde = {"id": mandat.revolut_kunde} if mandat.revolut_kunde else {"email": mandat.email}
	auftrag = merchant(
		"auftrag_anlegen",
		daten={
			"amount": cent(einstellungen().mandat_betrag),
			"currency": "EUR",
			"customer": kunde,
			"description": _("Erteilung des SEPA-Lastschriftmandats"),
			"merchant_order_data": {"reference": mandat.name},
		},
	)
	if not auftrag.get("id") or not auftrag.get("token"):
		raise MerchantFehler(0, "Revolut gab keinen Auftrag zurück")
	mandat.db_set(
		{
			"revolut_auftrag": auftrag["id"],
			"revolut_kunde": (auftrag.get("customer") or {}).get("id") or mandat.revolut_kunde,
			"status": ANGEFRAGT,
			"letzter_fehler": "",
		}
	)
	frappe.db.commit()
	return auftrag["token"]


@frappe.whitelist(methods=["POST"])
def mandat_widerrufen(mandat: str, grund: str | None = None) -> str:
	"""Knopf am Mandat: Der Kunde hat widerrufen. Ab dann Überweisung; das Mandat bleibt im Verzeichnis."""
	frappe.only_for(WIDERRUF_ROLLEN)
	doc = frappe.get_doc("TC Lastschriftmandat", mandat)
	if doc.status not in (ERTEILT, AKTIV):
		frappe.throw(_("Nur ein erteiltes oder aktives Mandat lässt sich widerrufen."))
	doc.db_set({"status": WIDERRUFEN, "letzter_fehler": (grund or "")[:500]})
	_kunde_ohne_mandat(doc.kunde, doc.mandatsreferenz)
	doc.add_comment("Info", _("Widerrufen von {0}. {1}").format(frappe.session.user, grund or ""))
	return WIDERRUFEN


def _kunde_ohne_mandat(kunde: str, referenz: str | None):
	from tc_backoffice.rechnung.zahlung import UEBERWEISUNG

	if referenz and frappe.db.get_value("Customer", kunde, "tc_mandatsreferenz") != referenz:
		return
	k = frappe.get_doc("Customer", kunde)
	k.tc_zahlungsweg = UEBERWEISUNG
	k.tc_mandatsreferenz = None
	k.flags.ignore_permissions = True
	k.save()


# --- Meldungen von Revolut ----------------------------------------------------------------------


@frappe.whitelist(allow_guest=True, methods=["POST"])
def revolut_meldung():
	"""Eingang der Meldungen von Revolut (Webhook). Adresse:
	/api/method/tc_backoffice.lastschrift.revolut_meldung
	"""
	return meldung_annehmen(
		frappe.request.get_data() or b"",
		frappe.get_request_header(KOPF_ZEIT),
		frappe.get_request_header(KOPF_SIGNATUR),
	)


def meldung_annehmen(roh: bytes, zeitstempel: str | None, signatur: str | None) -> dict:
	if not signatur_stimmt(roh, zeitstempel, signatur):
		# Ohne Eintrag in die Datenbank: Unbekannte sollen nichts schreiben können.
		frappe.local.response.http_status_code = 401
		return {"ergebnis": "abgewiesen"}
	if not dienst_aktiv("revolut_lastschrift"):
		frappe.local.response.http_status_code = 503
		return {"ergebnis": "ausgeschaltet"}
	try:
		daten = json.loads(roh.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		daten = None
	if not isinstance(daten, dict) or not isinstance(daten.get("event"), str):
		frappe.local.response.http_status_code = 400
		return {"ergebnis": "unlesbar"}
	ereignis = daten["event"][:60]
	auftrag = str(daten.get("order_id") or "")[:64]
	streitfall = str(daten.get("dispute_id") or (daten.get("id") if ereignis.startswith("DISPUTE_") else "") or "")[:64]
	if not (auftrag or streitfall):
		return {"ergebnis": "ignoriert"}
	schluessel = hashlib.sha256(f"{ereignis}|{auftrag}|{streitfall}".encode()).hexdigest()
	if frappe.db.get_value("TC Revolut Meldung", {"schluessel": schluessel}, "verarbeitet"):
		return {"ergebnis": "bereits verarbeitet"}
	vorher = frappe.session.user
	frappe.set_user("Administrator")
	try:
		ergebnis = streitfall_abgleichen(streitfall) if ereignis.startswith("DISPUTE_") else auftrag_abgleichen(auftrag)
		_meldung_festhalten(schluessel, ereignis, auftrag, ergebnis)
		frappe.db.commit()
		return {"ergebnis": ergebnis}
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="TC Revolut-Meldung nicht verarbeitet")
		# Revolut wiederholt die Meldung; der stündliche Abgleich liest den Stand ohnehin nach.
		frappe.local.response.http_status_code = 500
		return {"ergebnis": "fehler"}
	finally:
		frappe.set_user(vorher)


def _meldung_festhalten(schluessel: str, ereignis: str, auftrag: str, ergebnis: str):
	fertig = 0 if ergebnis in ("offen", "unbekannt") else 1
	name = frappe.db.get_value("TC Revolut Meldung", {"schluessel": schluessel}, "name")
	if name:
		frappe.db.set_value("TC Revolut Meldung", name, {"ergebnis": ergebnis, "verarbeitet": fertig})
		return
	frappe.get_doc(
		{
			"doctype": "TC Revolut Meldung",
			"schluessel": schluessel,
			"ereignis": ereignis,
			"revolut_auftrag": auftrag,
			"ergebnis": ergebnis,
			"verarbeitet": fertig,
		}
	).insert(ignore_permissions=True)


def auftrag_abgleichen(auftrag_id: str) -> str:
	"""Liest den Auftrag bei Revolut nach und verarbeitet ihn genau einmal.

	Der Inhalt der Meldung entscheidet nichts: maßgeblich ist allein der nachgelesene Stand.
	"""
	einzug = frappe.db.get_value("TC Lastschrift", {"revolut_auftrag": auftrag_id}, "name")
	if einzug:
		return einzug_abgleichen(einzug)
	mandat = frappe.db.get_value("TC Lastschriftmandat", {"revolut_auftrag": auftrag_id}, "name")
	if mandat:
		return mandat_abgleichen(mandat)
	return "unbekannt"


def _sperren(doctype: str, name: str):
	# Neue Transaktion vor der Sperre, damit danach der zuletzt gespeicherte Stand gelesen wird.
	frappe.db.commit()
	frappe.db.sql(f"select name from `tab{doctype}` where name=%s for update", name)
	return frappe.get_doc(doctype, name)


# --- Mandat -------------------------------------------------------------------------------------


def mandat_abgleichen(name: str) -> str:
	mandat = _sperren("TC Lastschriftmandat", name)
	if mandat.status in (AKTIV, WIDERRUFEN, ERSETZT):
		if mandat.status == AKTIV and not mandat.pruefbetrag_erstattet:
			_pruefbetrag_erstatten(mandat)
		return "bereits verarbeitet"
	auftrag = merchant("auftrag_lesen", mandat.revolut_auftrag)
	mittel = _zahlungsmittel(auftrag)
	grund = _gescheitert(auftrag)
	if grund:
		mandat.db_set({"status": MANDAT_FEHLGESCHLAGEN, "letzter_fehler": _("Revolut: {0}").format(grund)[:500]})
		_alarm(_("Lastschriftmandat {0} ({1}) nicht erteilt: {2}").format(mandat.name, mandat.kunde, grund))
		frappe.db.commit()
		return "fehlgeschlagen"
	if not mittel:
		return "offen"
	if mandat.status in (ANGEFRAGT, MANDAT_FEHLGESCHLAGEN):
		_erteilt(mandat, auftrag, mittel)
	if auftrag.get("state") != ERFOLG:
		frappe.db.commit()
		return "erteilt"
	if not mittel.get("id"):
		frappe.db.commit()
		return "erteilt"
	_aktiv(mandat, auftrag, mittel)
	frappe.db.commit()
	_pruefbetrag_erstatten(mandat)
	return "aktiv"


def _erteilt(mandat, auftrag: dict, mittel: dict):
	mandat.db_set(
		{
			"status": ERTEILT,
			"mandatsreferenz": mittel["mandate_reference"],
			"kontoinhaber": (mittel.get("debtor_name") or "")[:140],
			"iban_endung": (mittel.get("debtor_iban_last_four") or "")[:4],
			"revolut_kunde": (auftrag.get("customer") or {}).get("id") or mandat.revolut_kunde,
			"erteilt_am": now_datetime(),
			"aufbewahren_bis": add_months(today(), cint(einstellungen().mandat_aufbewahrung_monate) or 14),
			"link_gueltig_bis": today(),  # der Link ist verbraucht
			"letzter_fehler": "",
		}
	)
	_bestaetigung(mandat)


def _aktiv(mandat, auftrag: dict, mittel: dict):
	from tc_backoffice.rechnung.zahlung import LASTSCHRIFT

	for alt in frappe.get_all(
		"TC Lastschriftmandat",
		filters={"kunde": mandat.kunde, "status": AKTIV, "name": ["!=", mandat.name]},
		pluck="name",
	):
		frappe.db.set_value("TC Lastschriftmandat", alt, "status", ERSETZT)
	mandat.db_set({"status": AKTIV, "revolut_zahlungsmittel": mittel["id"]})
	kunde = frappe.get_doc("Customer", mandat.kunde)
	kunde.tc_zahlungsweg = LASTSCHRIFT
	kunde.tc_mandatsreferenz = mandat.mandatsreferenz
	kunde.flags.ignore_permissions = True
	kunde.save()
	kunde.add_comment("Info", _("SEPA-Lastschriftmandat {0} aktiv ({1}).").format(mandat.mandatsreferenz, mandat.name))


def _bestaetigung(mandat):
	"""Bestätigung des Mandats an den Kunden; Revolut verschickt sie nicht."""
	e = einstellungen()
	frappe.sendmail(
		recipients=[mandat.email],
		sender=e.rechnung_absender,
		subject=_("Bestätigung Ihres SEPA-Lastschriftmandats {0}").format(mandat.mandatsreferenz),
		message=_(
			"<p>Guten Tag,</p><p>vielen Dank, wir bestätigen Ihr SEPA-Basislastschriftmandat.</p>"
			"<p>Zahlungsempfänger: {0}<br>Gläubiger-Identifikationsnummer: {1}<br>Mandatsreferenz: {2}<br>"
			"Kontoinhaber: {3}<br>IBAN: endet auf {4}<br>Erteilt am: {5}</p>"
			"<p>Wir ziehen künftig die Beträge unserer Rechnungen ein. Jede Rechnung nennt Betrag und Einzugstag "
			"und kommt mindestens zwei Kalendertage vor dem Einzug. Den Betrag bei Erteilung erstatten wir. "
			"Sie können innerhalb von acht Wochen ab Belastung die Erstattung des Betrags verlangen; es gelten "
			"die mit Ihrer Bank vereinbarten Bedingungen.</p><p>Mit freundlichen Grüßen<br>{0}</p>"
		).format(
			_empfaenger(),
			mandat.glaeubiger_id or e.glaeubiger_id,
			mandat.mandatsreferenz,
			frappe.utils.escape_html(mandat.kontoinhaber or ""),
			mandat.iban_endung or "",
			frappe.format(getdate(mandat.erteilt_am), "Date"),
		),
		reference_doctype="TC Lastschriftmandat",
		reference_name=mandat.name,
		delayed=True,
	)
	mandat.db_set("bestaetigt_am", now_datetime())


def _pruefbetrag_erstatten(mandat):
	try:
		merchant(
			"erstatten",
			mandat.revolut_auftrag,
			{"amount": cent(einstellungen().mandat_betrag), "description": _("Erstattung Erteilung des Mandats")},
		)
	except MerchantFehler as f:
		mandat.db_set("letzter_fehler", _("Erstattung fehlgeschlagen: {0}").format(f)[:500])
		_alarm(_("Betrag bei Erteilung des Mandats {0} nicht erstattet: {1}").format(mandat.name, f))
		frappe.db.commit()
		return
	mandat.db_set("pruefbetrag_erstattet", 1)
	frappe.db.commit()


# --- Einzug -------------------------------------------------------------------------------------


def angekuendigt_am(rechnung: str):
	"""Tag, an dem die Rechnung (die Ankündigung) verschickt wurde; None, solange sie nicht raus ist."""
	versendet = frappe.db.get_value("TC Rechnungslauf", {"rechnung": rechnung, "versendet_am": ["is", "set"]}, "versendet_am")
	if not versendet:
		versendet = frappe.db.get_value(
			"Communication",
			{
				"reference_doctype": "Sales Invoice",
				"reference_name": rechnung,
				"sent_or_received": "Sent",
				"communication_medium": "Email",
			},
			"communication_date",
			order_by="communication_date asc",
		)
	return getdate(versendet) if versendet else None


def faellige_rechnungen(heute=None) -> list[str]:
	heute = getdate(heute or today())
	return frappe.get_all(
		"Sales Invoice",
		filters={
			"docstatus": 1,
			"tc_lastschrift": 1,
			"is_return": 0,
			"currency": "EUR",
			"outstanding_amount": [">", 0],
			"tc_einzugstag": ["<=", heute],
		},
		pluck="name",
		order_by="tc_einzugstag asc, name asc",
	)


def einzuege_ausloesen(heute=None) -> dict:
	"""Fällige Einzüge auslösen. Jede Rechnung wird höchstens einmal eingezogen."""
	ergebnis = {}
	if not dienst_aktiv("revolut_lastschrift"):
		return ergebnis
	heute = getdate(heute or today())
	for rechnung in faellige_rechnungen(heute):
		try:
			schritt = einzug_ausloesen(rechnung, heute)
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"TC Lastschrift {rechnung}")
			schritt = "fehler"
		ergebnis[schritt] = ergebnis.get(schritt, 0) + 1
		frappe.db.commit()
	return ergebnis


def einzug_ausloesen(rechnung: str, heute=None) -> str:
	heute = getdate(heute or today())
	vorhanden = frappe.db.get_value("TC Lastschrift", {"rechnung": rechnung}, ["name", "status"], as_dict=True)
	if vorhanden and vorhanden.status != GEPLANT:
		return "schon da"
	si = frappe.get_doc("Sales Invoice", rechnung)
	angekuendigt = angekuendigt_am(rechnung)
	if not angekuendigt:
		return "nicht angekündigt"
	if heute < max(getdate(si.tc_einzugstag), add_days(angekuendigt, MINDEST_VORLAUF)):
		return "zu früh"
	if vorhanden:
		einzug = _sperren("TC Lastschrift", vorhanden.name)
		if einzug.status != GEPLANT:
			return "schon da"
		mandat = frappe.get_doc("TC Lastschriftmandat", einzug.mandat)
	else:
		mandat_name = frappe.db.get_value(
			"TC Lastschriftmandat",
			{"kunde": si.customer, "status": AKTIV, "mandatsreferenz": si.tc_mandatsreferenz},
			"name",
		)
		betrag = Decimal(str(si.outstanding_amount)).quantize(CENT, ROUND_HALF_UP)
		einzug = frappe.get_doc(
			{
				"doctype": "TC Lastschrift",
				"rechnung": si.name,
				"kunde": si.customer,
				"mandat": mandat_name,
				"mandatsreferenz": si.tc_mandatsreferenz,
				"status": GEPLANT,
				"betrag": betrag,
				"gebuehr": gebuehr(betrag),
				"angekuendigt_am": angekuendigt,
				"einzugstag": heute,
			}
		).insert(ignore_permissions=True)
		if not mandat_name:
			# Die Ankündigung nannte dieses Mandat; ohne es kein Einzug, die Rechnung wartet auf Überweisung.
			_gescheitert_einzug(einzug, _("Kein aktives Mandat mit der Referenz {0}.").format(si.tc_mandatsreferenz))
			return FEHLGESCHLAGEN
		mandat = frappe.get_doc("TC Lastschriftmandat", mandat_name)
		frappe.db.commit()
	if mandat.status != AKTIV or not mandat.revolut_zahlungsmittel:
		_gescheitert_einzug(einzug, _("Mandat {0} ist nicht aktiv.").format(mandat.name))
		return FEHLGESCHLAGEN
	try:
		if not einzug.revolut_auftrag:
			auftrag = merchant(
				"auftrag_anlegen",
				daten={
					"amount": cent(einzug.betrag),
					"currency": "EUR",
					"customer": {"id": mandat.revolut_kunde},
					"description": _("Rechnung {0}").format(si.name),
					"merchant_order_data": {"reference": si.name},
				},
			)
			if not auftrag.get("id"):
				raise MerchantFehler(0, "Revolut gab keinen Auftrag zurück")
			einzug.db_set("revolut_auftrag", auftrag["id"])
			frappe.db.commit()
		elif _zahlungen(merchant("auftrag_lesen", einzug.revolut_auftrag)):
			# Abbruch nach dem Bezahlen: nicht noch einmal einziehen.
			return _ausgeloest(einzug, mandat, None)
		zahlung = merchant(
			"bezahlen",
			einzug.revolut_auftrag,
			{"saved_payment_method": {"type": "sepa_direct_debit", "id": mandat.revolut_zahlungsmittel, "initiator": "merchant"}},
		)
	except MerchantFehler as f:
		if f.voruebergehend:
			einzug.db_set("grund", str(f)[:500])
			return GEPLANT  # nächster Lauf versucht es wieder
		_gescheitert_einzug(einzug, _("Revolut lehnt den Einzug ab: {0}").format(f))
		return FEHLGESCHLAGEN
	return _ausgeloest(einzug, mandat, zahlung.get("id"))


def _ausgeloest(einzug, mandat, zahlung_id) -> str:
	einzug.db_set(
		{"status": AUSGELOEST, "ausgeloest_am": now_datetime(), "revolut_zahlung": zahlung_id or einzug.revolut_zahlung, "grund": ""}
	)
	mandat.db_set(
		{
			"letzter_einzug": today(),
			"aufbewahren_bis": add_months(today(), cint(einstellungen().mandat_aufbewahrung_monate) or 14),
		}
	)
	frappe.db.commit()
	return AUSGELOEST


def einzug_abgleichen(name: str) -> str:
	einzug = _sperren("TC Lastschrift", name)
	if einzug.status != AUSGELOEST:
		return "bereits verarbeitet"
	auftrag = merchant("auftrag_lesen", einzug.revolut_auftrag)
	if auftrag.get("state") == ERFOLG:
		if cent(einzug.betrag) != cint(auftrag.get("amount")) or (auftrag.get("currency") or "EUR") != "EUR":
			_alarm(_("Lastschrift {0}: Betrag bei Revolut weicht ab, nicht gebucht.").format(einzug.name))
			frappe.db.commit()
			return "abweichung"
		_eingegangen(einzug)
		frappe.db.commit()
		return "eingegangen"
	grund = _gescheitert(auftrag)
	if grund:
		_gescheitert_einzug(einzug, _("Revolut: {0}").format(grund))
		return "fehlgeschlagen"
	return "offen"


def _bankkonto() -> tuple[str | None, str | None]:
	"""(Bank Account, Sachkonto) für die Einzüge."""
	from tc_backoffice.einrichtung.rechnung import BANKKONTO

	e = einstellungen()
	name = e.get("lastschrift_bankkonto") or e.get("revolut_bankkonto")
	if not name:
		name = frappe.db.get_value("Bank Account", {"account_name": BANKKONTO, "is_company_account": 1}, "name")
	return name, frappe.db.get_value("Bank Account", name, "account") if name else None


def _eingegangen(einzug):
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	from tc_backoffice.einrichtung.rechnung import ZAHLUNGSART
	from tc_backoffice.rechnung.zahlung import LASTSCHRIFT

	bank, sachkonto = _bankkonto()
	if not sachkonto:
		raise frappe.ValidationError(_("Kein Bankkonto für Einzüge eingerichtet."))
	si = frappe.get_doc("Sales Invoice", einzug.rechnung)
	betrag = float(einzug.betrag)
	if Decimal(str(si.outstanding_amount)).quantize(CENT) < Decimal(str(einzug.betrag)).quantize(CENT):
		_alarm(
			_("Lastschrift {0}: Rechnung {1} ist inzwischen anders beglichen; Eingang {2} € prüfen.").format(
				einzug.name, si.name, einzug.betrag
			)
		)
		betrag = float(si.outstanding_amount)
	pe = get_payment_entry("Sales Invoice", si.name, party_amount=betrag, bank_account=sachkonto)
	pe.mode_of_payment = ZAHLUNGSART[LASTSCHRIFT]
	pe.bank_account = bank
	pe.reference_no = einzug.revolut_auftrag
	pe.reference_date = today()
	pe.remarks = _("SEPA-Lastschrift {0}, Mandat {1}").format(einzug.name, einzug.mandatsreferenz)
	pe.flags.ignore_permissions = True
	pe.insert()
	pe.submit()
	einzug.db_set({"status": EINGEGANGEN, "zahlung": pe.name, "eingegangen_am": now_datetime()})


def _gescheitert_einzug(einzug, grund: str):
	"""Fehlschlag: die Rechnung bleibt offen und wartet auf Überweisung; Meldung in Raven."""
	einzug.db_set({"status": FEHLGESCHLAGEN, "grund": grund[:500]})
	frappe.get_doc("Sales Invoice", einzug.rechnung).add_comment(
		"Info", _("Lastschrift {0} fehlgeschlagen: {1}. Die Rechnung ist offen.").format(einzug.name, grund)
	)
	_alarm(_("Lastschrift {0} für Rechnung {1} ({2}) fehlgeschlagen: {3}").format(einzug.name, einzug.rechnung, einzug.kunde, grund))
	frappe.db.commit()


def streitfall_abgleichen(streitfall_id: str) -> str:
	"""Rückgabe durch den Kunden (Streitfall bei SEPA endgültig): Zahlung stornieren, Rechnung wieder offen."""
	streit = merchant("streitfall_lesen", streitfall_id)
	auftrag, zahlung = streit.get("order_id"), streit.get("payment_id")
	name = None
	if auftrag:
		name = frappe.db.get_value("TC Lastschrift", {"revolut_auftrag": auftrag}, "name")
	if not name and zahlung:
		name = frappe.db.get_value("TC Lastschrift", {"revolut_zahlung": zahlung}, "name")
	if not name:
		return "unbekannt"
	if (streit.get("state") or "").lower() in GEWONNEN:
		return "ignoriert"
	einzug = _sperren("TC Lastschrift", name)
	if einzug.status not in (EINGEGANGEN, AUSGELOEST):
		return "bereits verarbeitet"
	grund = _("Rückgabe durch den Kunden ({0})").format(streit.get("reason") or streit.get("state") or "Streitfall")
	if einzug.zahlung:
		pe = frappe.get_doc("Payment Entry", einzug.zahlung)
		if pe.docstatus == 1:
			pe.flags.ignore_permissions = True
			pe.cancel()
	einzug.db_set({"status": ZURUECKGEGEBEN, "zurueckgegeben_am": now_datetime(), "grund": grund[:500]})
	frappe.get_doc("Sales Invoice", einzug.rechnung).add_comment(
		"Info", _("Lastschrift {0} zurückgegeben. Die Rechnung ist wieder offen.").format(einzug.name)
	)
	_alarm(
		_("Lastschrift {0} für Rechnung {1} ({2}) zurückgegeben: Rechnung wieder offen, Mandat prüfen.").format(
			einzug.name, einzug.rechnung, einzug.kunde
		)
	)
	frappe.db.commit()
	return "zurückgegeben"


# --- Planer -------------------------------------------------------------------------------------


def stuendlich():
	"""Planer: offene Stände bei Revolut nachlesen (falls eine Meldung fehlt), dann fällige Einzüge."""
	if not dienst_aktiv("revolut_lastschrift"):
		return
	for doctype, status, abgleich in (
		("TC Lastschrift", [AUSGELOEST], einzug_abgleichen),
		("TC Lastschriftmandat", [ANGEFRAGT, ERTEILT], mandat_abgleichen),
	):
		for name in frappe.get_all(doctype, filters={"status": ["in", status], "revolut_auftrag": ["is", "set"]}, pluck="name"):
			try:
				abgleich(name)
			except Exception:
				frappe.db.rollback()
				frappe.log_error(title=f"TC Lastschrift-Abgleich {name}")
	for name in frappe.get_all("TC Lastschriftmandat", filters={"status": AKTIV, "pruefbetrag_erstattet": 0}, pluck="name"):
		_pruefbetrag_erstatten(frappe.get_doc("TC Lastschriftmandat", name))
	einzuege_ausloesen()


# --- Hilfen -------------------------------------------------------------------------------------


def _empfaenger() -> str:
	from tc_backoffice.rechnung.zahlung import empfaenger

	return empfaenger()


def _alarm(text: str):
	from tc_backoffice.meldungen import raven_melden

	raven_melden(text)
