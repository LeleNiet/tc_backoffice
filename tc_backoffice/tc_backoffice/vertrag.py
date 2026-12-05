"""BO-14: Vertrag und Unterschrift über Documenso. Plan, „1. Vertrieb“ und „Eingehende Meldungen“.

Ablauf:
1. Der Deal kommt in die Stufe „Vertrag“ (Pflichtfelder und Vertretungsbefugnis prüft BO-05).
   Die App baut aus allen aktiven „TC Vertragsvorlage“ das Vertragspaket in Documenso und lässt
   Documenso die Mail zur Unterschrift schicken. Festgehalten im „TC Vertrag“ mit Fassungen.
2. Erinnerung nach den Tagen aus den Einstellungen (Vorschlag 3 und 7), über Documenso.
3. Documenso meldet „unterschrieben“. Die Meldung allein gilt nie: das Geheimnis im Kopf wird
   geprüft, der Status wird bei Documenso nachgelesen, und jedes Dokument wird nur einmal
   verarbeitet. Sind alle Dokumente unterschrieben, hängen die PDFs mit Signaturprotokoll am
   Kunden und der Deal wird „Gewonnen“ (das legt über BO-08 Kunde, Abo und Mandant an).

Schlüssel der API und Geheimnis der Meldungen liegen nie im Repository und nie in der Datenbank.
Sie kommen aus dem Container: Umgebungsvariable, Datei (…_DATEI, etwa ein Docker-Secret) oder
site_config.json.
"""

import hmac
import json
import os
import time

import frappe
import requests
from frappe import _
from frappe.utils import cint, date_diff, get_datetime, now_datetime, nowdate

from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import (
	dienst_aktiv,
	einstellungen,
)

ZEITLIMIT = 20
OFFEN = ("Entwurf", "Versendet")
# Documenso Community Edition ab v2.22: API v1 für Vorlagen, Versand, Erinnerung und Status;
# das versiegelte PDF liefert nur API v2 ohne S3-Speicher. Alle Pfade an dieser einen Stelle.
PFADE = {
	"erzeugen": ("POST", "/api/v1/templates/{id}/generate-document"),
	"senden": ("POST", "/api/v1/documents/{id}/send"),
	"erinnern": ("POST", "/api/v1/documents/{id}/resend"),
	"lesen": ("GET", "/api/v1/documents/{id}"),
	"pdf": ("GET", "/api/v2/document/{id}/download"),
}
KOPF_GEHEIMNIS = "X-Documenso-Secret"


class DocumensoFehler(Exception):
	def __init__(self, status: int, meldung: str):
		super().__init__(f"{status} {meldung}")
		self.status, self.meldung = status, meldung


# --- Zugang -----------------------------------------------------------------------------------


def _aus_container(name: str) -> str | None:
	wert = os.environ.get(name)
	datei = os.environ.get(f"{name}_DATEI")
	if not wert and datei and os.path.exists(datei):
		with open(datei, encoding="utf-8") as f:
			wert = f.read().strip()
	return wert or frappe.conf.get(name.lower())


def schluessel() -> str:
	wert = _aus_container("TC_DOCUMENSO_SCHLUESSEL")
	if not wert:
		raise DocumensoFehler(0, "Schlüssel für Documenso fehlt im Container")
	return wert


def geheimnis_stimmt(kopf: str | None) -> bool:
	"""Vergleich in konstanter Zeit. Ohne eingerichtetes Geheimnis wird jede Meldung abgewiesen."""
	soll = _aus_container("TC_DOCUMENSO_GEHEIMNIS")
	if not soll or not kopf:
		return False
	return hmac.compare_digest(soll.encode(), kopf.encode())


def documenso(art: str, kennung, daten: dict | None = None, roh: bool = False):
	"""Ein Aufruf an Documenso. Gibt JSON (oder bei roh die Bytes) zurück, wirft DocumensoFehler."""
	basis = (einstellungen().get("documenso_url") or "").rstrip("/")
	if not basis:
		raise DocumensoFehler(0, "Adresse von Documenso fehlt in den Einstellungen")
	methode, muster = PFADE[art]
	pfad = muster.format(id=int(kennung))
	start, status, fehler = time.monotonic(), 0, ""
	try:
		antwort = requests.request(
			methode,
			basis + pfad,
			json=daten if methode == "POST" else None,
			params={"version": "signed"} if art == "pdf" else None,
			headers={
				"Authorization": f"Bearer {schluessel()}",
				"Accept": "application/pdf" if roh else "application/json",
			},
			timeout=ZEITLIMIT,
		)
		status = antwort.status_code
		if status >= 400:
			fehler = f"HTTP {status}"
			raise DocumensoFehler(status, fehler)
		if roh:
			return antwort.content
		try:
			return antwort.json() if antwort.content else {}
		except ValueError:
			fehler = "keine JSON-Antwort"
			raise DocumensoFehler(status, fehler) from None
	except requests.RequestException as e:
		fehler = type(e).__name__
		raise DocumensoFehler(0, fehler) from None
	finally:
		_protokoll(methode, pfad, status, int((time.monotonic() - start) * 1000), fehler)


def _protokoll(methode, pfad, status, dauer, fehler):
	"""Wie bei der Schnittstelle zum Produkt: Aufruf ohne Inhalte, ohne Personendaten."""
	try:
		frappe.get_doc(
			{
				"doctype": "TC Schnittstellenprotokoll",
				"methode": methode,
				"pfad": f"documenso {pfad}"[:140],
				"status_code": status,
				"dauer_ms": dauer,
				"fehler": (fehler or "")[:140],
			}
		).insert(ignore_permissions=True)
	except Exception:
		frappe.log_error(title="TC Schnittstellenprotokoll nicht geschrieben")


# --- Regeln am Deal -----------------------------------------------------------------------------


def unterschrift_pflicht() -> bool:
	return dienst_aktiv("documenso") and bool(einstellungen().get("gewonnen_nur_mit_unterschrift"))


def deal_pruefen(doc, method=None):
	"""Mit Documenso setzt nur die geprüfte Meldung „unterschrieben“ einen Deal auf „Gewonnen“."""
	if doc.get("status") != "Gewonnen" or not (doc.is_new() or doc.has_value_changed("status")):
		return
	if unterschrift_pflicht() and not doc.flags.get("tc_unterschrieben"):
		frappe.throw(
			_("„Gewonnen“ setzt das System, sobald der Vertrag in Documenso unterschrieben ist."),
			title=_("Unterschrift fehlt"),
		)


def deal_geaendert(doc, method=None):
	"""Stufe „Vertrag“: Vertragspaket bauen und zur Unterschrift schicken (im Hintergrund)."""
	if doc.get("status") == "Vertrag" and doc.has_value_changed("status") and dienst_aktiv("documenso"):
		frappe.enqueue(
			"tc_backoffice.vertrag.senden_im_hintergrund",
			deal=doc.name,
			enqueue_after_commit=True,
			queue="short",
		)


# --- Versand ------------------------------------------------------------------------------------


@frappe.whitelist()
def vertrag_senden(deal: str) -> str:
	"""Knopf im Deal. Gibt den Namen des TC Vertrag zurück."""
	frappe.only_for(("TC Vertrieb", "TC Geschäftsführung", "System Manager"))
	frappe.has_permission("CRM Deal", "write", deal, throw=True)
	return senden(deal)


def senden_im_hintergrund(deal: str):
	try:
		senden(deal, still=True)
	except Exception as e:
		frappe.db.rollback()
		offen = frappe.db.get_value("TC Vertrag", {"deal": deal, "status": "Entwurf"}, "name")
		if offen:
			frappe.db.set_value("TC Vertrag", offen, "letzter_fehler", str(e)[:500])
		_alarm(_("Vertrag für Deal {0} nicht versendet: {1}").format(deal, str(e)[:200]))
		frappe.db.commit()


def senden(deal_name: str, still: bool = False) -> str:
	"""Baut das Vertragspaket und lässt Documenso die Mail zur Unterschrift schicken.

	Wiederholbar: Ein abgebrochener Versand („Entwurf“) wird fortgesetzt; jedes in Documenso
	angelegte Dokument wird sofort festgehalten, damit nichts doppelt entsteht.
	"""
	if not dienst_aktiv("documenso"):
		frappe.throw(_("Die Anbindung an Documenso ist in den Einstellungen ausgeschaltet."))
	deal = frappe.get_doc("CRM Deal", deal_name)
	if deal.status != "Vertrag":
		frappe.throw(_("Der Vertrag geht nur in der Stufe „Vertrag“ raus."))
	if not deal.get("tc_vertretung_geprueft"):
		frappe.throw(_("Ohne geprüfte Vertretungsbefugnis geht kein Vertrag raus."))
	if not deal.get("tc_unterzeichner_email") or not deal.get("tc_unterzeichner_name"):
		frappe.throw(_("Name und E-Mail des Unterzeichners fehlen."))

	versendet = frappe.db.get_value("TC Vertrag", {"deal": deal.name, "status": "Versendet"}, "name")
	if versendet:
		if still:
			return versendet
		frappe.throw(_("Der Vertrag {0} ist schon versendet.").format(versendet))
	name = frappe.db.get_value("TC Vertrag", {"deal": deal.name, "status": "Entwurf"}, "name")
	vertrag = frappe.get_doc("TC Vertrag", name) if name else _neuer_vertrag(deal)
	frappe.db.commit()

	s = einstellungen()
	for zeile in vertrag.dokumente:
		if zeile.documenso_id:
			continue
		vorlage = frappe.get_doc("TC Vertragsvorlage", zeile.vorlage)
		antwort = documenso(
			"erzeugen",
			vorlage.documenso_vorlage,
			{
				"title": f"{vorlage.titel} - {deal.get('organization') or deal.name} (Fassung {zeile.fassung})",
				"externalId": f"{vertrag.name}/{zeile.idx}",
				"recipients": [
					{
						"id": vorlage.documenso_empfaenger,
						"email": deal.tc_unterzeichner_email,
						"name": deal.tc_unterzeichner_name,
					}
				],
				"meta": {
					"subject": s.vertrag_betreff,
					"message": (s.vertrag_nachricht or "").replace("{name}", deal.tc_unterzeichner_name),
					"language": "de",
					"timezone": "Europe/Berlin",
				},
			},
		)
		empfaenger = [
			e
			for e in antwort.get("recipients") or []
			if (e.get("email") or "").lower() == deal.tc_unterzeichner_email.lower()
		]
		zeile.documenso_id = cint(antwort.get("documentId"))
		zeile.empfaenger_id = cint(empfaenger[0]["recipientId"]) if empfaenger else 0
		if not zeile.documenso_id:
			raise DocumensoFehler(0, "Documenso gab keine Dokument-ID zurück")
		vertrag.save(ignore_permissions=True)
		frappe.db.commit()

	for zeile in vertrag.dokumente:
		if zeile.status == "Erstellt":
			documenso("senden", zeile.documenso_id, {"sendEmail": True})
			zeile.status = "Versendet"
			vertrag.save(ignore_permissions=True)
			frappe.db.commit()

	vertrag.status = "Versendet"
	vertrag.versendet_am = now_datetime()
	vertrag.letzter_fehler = ""
	vertrag.save(ignore_permissions=True)
	deal.add_comment(
		"Info",
		_("Vertrag {0} zur Unterschrift an {1} geschickt ({2}).").format(
			vertrag.name, deal.tc_unterzeichner_email, vertrag.fassungen
		),
	)
	frappe.db.commit()
	return vertrag.name


def _neuer_vertrag(deal):
	vorlagen = frappe.get_all(
		"TC Vertragsvorlage",
		filters={"aktiv": 1},
		fields=["name", "fassung"],
		order_by="reihenfolge asc, name asc",
	)
	if not vorlagen:
		frappe.throw(_("Es gibt keine aktive Vertragsvorlage."))
	return frappe.get_doc(
		{
			"doctype": "TC Vertrag",
			"deal": deal.name,
			"status": "Entwurf",
			"unterzeichner_name": deal.tc_unterzeichner_name,
			"unterzeichner_email": deal.tc_unterzeichner_email,
			"fassungen": ", ".join(f"{v.name} {v.fassung}" for v in vorlagen)[:140],
			"dokumente": [{"vorlage": v.name, "fassung": v.fassung, "status": "Erstellt"} for v in vorlagen],
		}
	).insert(ignore_permissions=True)


# --- Erinnerung ---------------------------------------------------------------------------------


def erinnerungs_tage() -> list[int]:
	tage = []
	for teil in (einstellungen().get("vertrag_erinnerung_tage") or "").split(","):
		if teil.strip().isdigit():
			tage.append(int(teil.strip()))
	return sorted(set(tage))


def erinnern():
	"""Planer, täglich: Erinnerung über Documenso an alle, die noch nicht unterschrieben haben."""
	if not dienst_aktiv("documenso"):
		return
	tage = erinnerungs_tage()
	for name in frappe.get_all("TC Vertrag", filters={"status": "Versendet"}, pluck="name"):
		vertrag = frappe.get_doc("TC Vertrag", name)
		schon = cint(vertrag.erinnerungen)
		if schon >= len(tage) or not vertrag.versendet_am:
			continue
		if date_diff(nowdate(), get_datetime(vertrag.versendet_am).date()) < tage[schon]:
			continue
		try:
			for zeile in vertrag.dokumente:
				if zeile.status == "Versendet" and zeile.empfaenger_id:
					documenso("erinnern", zeile.documenso_id, {"recipients": [cint(zeile.empfaenger_id)]})
		except DocumensoFehler as e:
			frappe.db.set_value("TC Vertrag", name, "letzter_fehler", str(e)[:500])
			frappe.db.commit()
			continue
		# Erinnerungen, die wegen Ausfall übersprungen wurden, zählen mit: nie zwei Mails an einem Tag.
		erreicht = sum(
			1 for t in tage if date_diff(nowdate(), get_datetime(vertrag.versendet_am).date()) >= t
		)
		frappe.db.set_value("TC Vertrag", name, {"erinnerungen": erreicht, "letzter_fehler": ""})
		frappe.db.commit()


# --- Meldung von Documenso ----------------------------------------------------------------------

ABSCHLUSS = {"DOCUMENT_COMPLETED", "DOCUMENT_REJECTED", "DOCUMENT_CANCELLED"}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def documenso_meldung():
	"""Eingang der Meldungen von Documenso (Webhook). Adresse:
	/api/method/tc_backoffice.vertrag.documenso_meldung
	"""
	try:
		daten = json.loads(frappe.request.get_data(as_text=True) or "{}")
	except ValueError:
		daten = None
	return meldung_annehmen(frappe.get_request_header(KOPF_GEHEIMNIS), daten)


def meldung_annehmen(kopf: str | None, daten) -> dict:
	if not geheimnis_stimmt(kopf):
		# Ohne Eintrag in die Datenbank: Unbekannte sollen nichts schreiben können.
		frappe.local.response.http_status_code = 401
		return {"ergebnis": "abgewiesen"}
	if not dienst_aktiv("documenso"):
		frappe.local.response.http_status_code = 503
		return {"ergebnis": "ausgeschaltet"}
	if not isinstance(daten, dict) or not isinstance(daten.get("payload"), dict):
		frappe.local.response.http_status_code = 400
		return {"ergebnis": "unlesbar"}
	if daten.get("event") not in ABSCHLUSS:
		return {"ergebnis": "ignoriert"}
	kennung = cint(daten["payload"].get("id"))
	if not kennung:
		frappe.local.response.http_status_code = 400
		return {"ergebnis": "unlesbar"}
	vorher = frappe.session.user
	frappe.set_user("Administrator")
	try:
		return {"ergebnis": dokument_abgleichen(kennung)}
	finally:
		frappe.set_user(vorher)


def dokument_abgleichen(documenso_id: int) -> str:
	"""Liest den Status bei Documenso nach und verarbeitet ihn genau einmal.

	Der Inhalt der Meldung entscheidet nichts: maßgeblich ist allein der nachgelesene Status.
	"""
	vertrag_name = frappe.db.get_value(
		"TC Vertragsdokument", {"documenso_id": documenso_id, "parenttype": "TC Vertrag"}, "parent"
	)
	if not vertrag_name:
		return "unbekannt"
	# Sperre auf den Vertrag: Meldungen zu zwei Dokumenten desselben Pakets laufen nacheinander.
	# Neue Transaktion vor der Sperre, damit danach der zuletzt gespeicherte Stand gelesen wird.
	frappe.db.commit()
	frappe.db.sql("select name from `tabTC Vertrag` where name=%s for update", vertrag_name)
	vertrag = frappe.get_doc("TC Vertrag", vertrag_name)
	zeile = next(z for z in vertrag.dokumente if cint(z.documenso_id) == documenso_id)
	if zeile.status in ("Unterschrieben", "Abgelehnt") or vertrag.status not in OFFEN:
		return "bereits verarbeitet"

	nachgelesen = documenso("lesen", documenso_id)
	status = nachgelesen.get("status")
	if status == "COMPLETED":
		_unterschrieben(vertrag, zeile, nachgelesen)
		ergebnis = "unterschrieben"
	elif status in ("REJECTED", "CANCELLED"):
		_abgelehnt(vertrag, zeile, status)
		ergebnis = "abgelehnt"
	else:
		return "offen"
	frappe.db.commit()
	return ergebnis


def _unterschrieben(vertrag, zeile, nachgelesen: dict):
	unterzeichner = [e for e in nachgelesen.get("recipients") or [] if e.get("role", "SIGNER") == "SIGNER"]
	soll = (vertrag.unterzeichner_email or "").lower()
	treffer = [
		e
		for e in unterzeichner
		if (e.get("email") or "").lower() == soll and e.get("signingStatus") == "SIGNED"
	]
	if not treffer or any(e.get("signingStatus") != "SIGNED" for e in unterzeichner):
		frappe.throw(
			_(
				"Documenso meldet ein Dokument als fertig, das der Unterzeichner {0} nicht unterschrieben hat."
			).format(soll)
		)
	pdf = documenso("pdf", zeile.documenso_id, roh=True)
	if not pdf.startswith(b"%PDF"):
		raise DocumensoFehler(0, "Documenso lieferte kein PDF")
	datei = _datei(pdf, f"{vertrag.name}-{zeile.idx}-unterschrieben.pdf", "TC Vertrag", vertrag.name)
	zeile.status = "Unterschrieben"
	zeile.unterschrieben_am = _zeit(treffer[0].get("signedAt") or nachgelesen.get("completedAt"))
	zeile.pdf = datei
	zeile.protokoll = _(
		"Unterschrieben von {0} am {1}; Signaturprotokoll im PDF (Documenso-Dokument {2})."
	).format(treffer[0].get("email"), zeile.unterschrieben_am, zeile.documenso_id)
	if all(z.status == "Unterschrieben" for z in vertrag.dokumente):
		vertrag.status = "Unterschrieben"
		vertrag.unterschrieben_am = now_datetime()
		vertrag.save(ignore_permissions=True)
		_gewonnen(vertrag)
	else:
		vertrag.save(ignore_permissions=True)


def _gewonnen(vertrag):
	deal = frappe.get_doc("CRM Deal", vertrag.deal)
	if deal.status != "Gewonnen":
		deal.status = "Gewonnen"
		deal.flags.tc_unterschrieben = True
		deal.save(ignore_permissions=True)
	kunde = frappe.db.get_value("Customer", {"tc_crm_deal": deal.name}, "name")
	if not kunde:
		return
	vertrag.db_set("kunde", kunde)
	for zeile in vertrag.dokumente:
		inhalt = frappe.get_doc(
			"File", {"file_url": zeile.pdf, "attached_to_doctype": "TC Vertrag"}
		).get_content()
		_datei(inhalt, f"Vertrag-{vertrag.name}-{zeile.idx}-{zeile.fassung}.pdf", "Customer", kunde)
	frappe.db.set_value(
		"Customer", kunde, {"tc_vertrag": vertrag.name, "tc_vertrag_fassungen": vertrag.fassungen}
	)
	# BO-16: Link zum Lastschriftmandat, wenn die Lastschrift eingeschaltet ist
	from tc_backoffice.lastschrift import nach_unterschrift

	nach_unterschrift(kunde, vertrag.unterzeichner_email)


def _abgelehnt(vertrag, zeile, status: str):
	zeile.status = "Abgelehnt"
	vertrag.status = "Abgelehnt" if status == "REJECTED" else "Abgebrochen"
	vertrag.save(ignore_permissions=True)
	from tc_backoffice.vertrieb import aufgabe

	deal = frappe.get_doc("CRM Deal", vertrag.deal)
	aufgabe(
		deal,
		_("Vertrag {0} in Documenso {1}: nachfassen").format(vertrag.name, _(vertrag.status).lower()),
		nowdate(),
		deal.get("deal_owner"),
	)


def _datei(inhalt: bytes, dateiname: str, doctype: str, name: str) -> str:
	return (
		frappe.get_doc(
			{
				"doctype": "File",
				"file_name": dateiname,
				"attached_to_doctype": doctype,
				"attached_to_name": name,
				"is_private": 1,
				"content": inhalt,
			}
		)
		.insert(ignore_permissions=True)
		.file_url
	)


def _zeit(wert):
	if not wert:
		return now_datetime()
	try:
		from frappe.utils.data import convert_utc_to_system_timezone

		return convert_utc_to_system_timezone(
			get_datetime(str(wert).replace("Z", "").replace("T", " ")[:26])
		).replace(tzinfo=None)
	except Exception:
		return now_datetime()


def _alarm(text: str):
	from tc_backoffice.meldungen import raven_melden

	raven_melden(text)
