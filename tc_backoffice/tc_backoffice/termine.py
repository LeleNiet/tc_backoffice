"""BO-18: Terminbuchung über Microsoft Graph. Plan, „1. Vertrieb“, Stufe „Termin“.

Der SDR bucht den Termin direkt im Kalender des AE: freie Zeiten aus Outlook (getSchedule),
Einladung mit Teams-Link oder Adresse vor Ort an den Kunden. Der Termin steht danach am Deal
(Zeit, Art, Teams-Link, Kennung des Termins in Outlook).

Anmeldung als App (Client Credentials). Mandant und App-Kennung stehen in den Einstellungen,
das Geheimnis nur im Container (TC_GRAPH_GEHEIMNIS, siehe tc_backoffice.geheimnis). Ohne
Schalter „Microsoft Graph (Termine)“ geht kein Aufruf hinaus.
"""

import time
from datetime import datetime, timedelta

import frappe
import requests
from frappe import _
from frappe.utils import cint, get_datetime, getdate, now_datetime

from tc_backoffice import geheimnis
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import (
	dienst_aktiv,
	einstellungen,
)

GRAPH_URL = "https://graph.microsoft.com/v1.0"
LOGIN_URL = "https://login.microsoftonline.com"
ZEITZONE = "Europe/Berlin"
INTERVALL = 15  # Minuten je Zeichen der availabilityView
RASTER = 30  # Minuten zwischen zwei vorgeschlagenen Anfängen
ZEITLIMIT = 20
ARTEN = ("Teams", "Vor Ort")


class GraphFehler(Exception):
	pass


# --- Aufruf --------------------------------------------------------------------------------


def _basis(schluessel: str, vorgabe: str) -> str:
	return (frappe.conf.get(schluessel) or vorgabe).rstrip("/")


def _token() -> str:
	cache = frappe.cache()
	gespeichert = cache.get_value("tc_graph_token")
	if gespeichert and gespeichert.get("bis", 0) > time.time() + 60:
		return gespeichert["token"]
	e = einstellungen()
	mandant, app, geheim = e.get("graph_tenant"), e.get("graph_client_id"), geheimnis.lesen("graph_geheimnis")
	if not (mandant and app and geheim):
		raise GraphFehler(
			_("Microsoft Graph ist nicht vollständig eingerichtet (Mandant, App-Kennung, Geheimnis).")
		)
	try:
		antwort = requests.post(
			f"{_basis('tc_graph_login_url', LOGIN_URL)}/{mandant}/oauth2/v2.0/token",
			data={
				"grant_type": "client_credentials",
				"client_id": app,
				"client_secret": geheim,
				"scope": "https://graph.microsoft.com/.default",
			},
			timeout=ZEITLIMIT,
		)
	except requests.RequestException as fehler:
		raise GraphFehler(
			_("Anmeldung bei Microsoft nicht erreichbar ({0}).").format(type(fehler).__name__)
		) from None
	if antwort.status_code != 200:
		raise GraphFehler(_("Anmeldung bei Microsoft abgelehnt (Status {0}).").format(antwort.status_code))
	inhalt = antwort.json()
	cache.set_value(
		"tc_graph_token",
		{"token": inhalt["access_token"], "bis": time.time() + cint(inhalt.get("expires_in"))},
	)
	return inhalt["access_token"]


def aufruf(methode: str, pfad: str, daten: dict | None = None) -> dict:
	if not dienst_aktiv("graph"):
		raise GraphFehler(_("Microsoft Graph ist in den Einstellungen ausgeschaltet."))
	try:
		antwort = requests.request(
			methode,
			_basis("tc_graph_url", GRAPH_URL) + pfad,
			json=daten,
			headers={
				"Authorization": f"Bearer {_token()}",
				"Accept": "application/json",
				"Prefer": f'outlook.timezone="{ZEITZONE}"',
			},
			timeout=ZEITLIMIT,
		)
	except requests.RequestException as fehler:
		raise GraphFehler(
			_("Microsoft Graph nicht erreichbar ({0}).").format(type(fehler).__name__)
		) from None
	if antwort.status_code >= 400:
		raise GraphFehler(_("Microsoft Graph lehnt ab (Status {0}).").format(antwort.status_code))
	return antwort.json() if antwort.content else {}


# --- Kalender des AE ----------------------------------------------------------------------


def postfach(deal) -> str:
	"""Kalender des AE: am Deal gewählt, sonst die Vorgabe aus den Einstellungen."""
	ae = deal.get("tc_ae")
	adresse = frappe.db.get_value("User", ae, "email") if ae else None
	adresse = adresse or einstellungen().get("graph_postfach")
	if not adresse:
		frappe.throw(_("Kein Kalender: AE am Deal wählen oder Vorgabe in den Einstellungen setzen."))
	return adresse


def _zeit(text: str, tag) -> datetime:
	stunde, minute = (int(x) for x in (text or "").split(":")[:2])
	return datetime.combine(getdate(tag), datetime.min.time()).replace(hour=stunde, minute=minute)


def _arbeitstag(tag) -> tuple[datetime, datetime]:
	e = einstellungen()
	return _zeit(e.get("graph_tag_beginn") or "09:00", tag), _zeit(e.get("graph_tag_ende") or "17:00", tag)


def dauer_vorgabe() -> int:
	return cint(einstellungen().get("graph_termin_dauer")) or 60


def freie_anfaenge(
	belegung: str, beginn: datetime, ende: datetime, dauer: int, ab: datetime | None = None
) -> list[datetime]:
	"""Anfänge im Raster, an denen der ganze Termin frei ist ('0' in der availabilityView)."""
	noetig = -(-dauer // INTERVALL)
	treffer, start = [], beginn
	while start + timedelta(minutes=dauer) <= ende:
		i = int((start - beginn).total_seconds() // 60) // INTERVALL
		teil = belegung[i : i + noetig]
		if len(teil) == noetig and set(teil) == {"0"} and (ab is None or start >= ab):
			treffer.append(start)
		start += timedelta(minutes=RASTER)
	return treffer


def _fmt(zeit: datetime) -> str:
	return zeit.strftime("%Y-%m-%dT%H:%M:%S")


@frappe.whitelist()
def freie_zeiten(deal: str, tag: str, dauer: int | None = None) -> list[str]:
	"""Freie Anfänge im Kalender des AE an einem Tag (Ortszeit), als „JJJJ-MM-TT HH:MM:SS“."""
	doc = frappe.get_doc("CRM Deal", deal)
	doc.check_permission("write")
	dauer = cint(dauer) or dauer_vorgabe()
	adresse = postfach(doc)
	beginn, ende = _arbeitstag(tag)
	try:
		antwort = aufruf(
			"POST",
			f"/users/{adresse}/calendar/getSchedule",
			{
				"schedules": [adresse],
				"startTime": {"dateTime": _fmt(beginn), "timeZone": ZEITZONE},
				"endTime": {"dateTime": _fmt(ende), "timeZone": ZEITZONE},
				"availabilityViewInterval": INTERVALL,
			},
		)
	except GraphFehler as fehler:
		frappe.throw(str(fehler), title=_("Termine"))
	eintraege = antwort.get("value") or [{}]
	belegung = eintraege[0].get("availabilityView") or ""
	return [str(z) for z in freie_anfaenge(belegung, beginn, ende, dauer, ab=now_datetime())]


@frappe.whitelist(methods=["POST"])
def termin_buchen(deal: str, beginn: str, art: str, dauer: int | None = None, ort: str | None = None) -> dict:
	"""Bucht den Termin im Kalender des AE, lädt den Kunden ein und trägt ihn am Deal ein.

	Hat der Deal schon einen Termin in Outlook, wird dieser verschoben statt neu angelegt.
	"""
	doc = frappe.get_doc("CRM Deal", deal)
	doc.check_permission("write")
	if art not in ARTEN:
		frappe.throw(_("Art des Termins: Teams oder Vor Ort."))
	if art == "Vor Ort" and not (ort or "").strip():
		frappe.throw(_("Für einen Termin vor Ort fehlt die Adresse."))
	if not doc.get("email"):
		frappe.throw(_("Am Deal fehlt die E-Mail des Kunden für die Einladung."))
	start = get_datetime(beginn)
	if start <= now_datetime():
		frappe.throw(_("Der Termin liegt in der Vergangenheit."))
	ende = start + timedelta(minutes=cint(dauer) or dauer_vorgabe())
	adresse = postfach(doc)
	termin = {
		"subject": _("Träger Complete: Gespräch mit {0}").format(doc.get("organization_name") or doc.name),
		"start": {"dateTime": _fmt(start), "timeZone": ZEITZONE},
		"end": {"dateTime": _fmt(ende), "timeZone": ZEITZONE},
		"attendees": [{"emailAddress": {"address": doc.email}, "type": "required"}],
		"isOnlineMeeting": art == "Teams",
		"location": {"displayName": "Microsoft Teams" if art == "Teams" else ort.strip()},
		"allowNewTimeProposals": True,
	}
	if art == "Teams":
		termin["onlineMeetingProvider"] = "teamsForBusiness"
	vorhanden = doc.get("tc_termin_kennung")
	try:
		if vorhanden:
			antwort = aufruf("PATCH", f"/users/{adresse}/events/{vorhanden}", termin)
		else:
			antwort = aufruf("POST", f"/users/{adresse}/events", termin)
	except GraphFehler as fehler:
		frappe.throw(str(fehler), title=_("Termine"))

	doc.tc_termin = start
	doc.tc_termin_art = art
	doc.tc_termin_kennung = antwort.get("id") or vorhanden
	doc.tc_teams_link = ((antwort.get("onlineMeeting") or {}).get("joinUrl") or "") if art == "Teams" else ""
	doc.tc_termin_ort = "" if art == "Teams" else ort.strip()
	if not doc.get("next_step"):
		doc.next_step = _("Termin")
	if not doc.get("tc_naechster_schritt_datum"):
		doc.tc_naechster_schritt_datum = getdate(start)
	doc.save()
	doc.add_comment(
		"Info",
		_("Termin {0} ({1}) im Kalender von {2} gebucht.").format(
			start.strftime("%d.%m.%Y %H:%M"), art, adresse
		),
	)
	return {"termin": str(start), "teams_link": doc.tc_teams_link, "kennung": doc.tc_termin_kennung}
