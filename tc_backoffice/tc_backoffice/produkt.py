"""BO-08: Schnittstelle zum Produkt nach docs/schnittstelle/produkt.openapi.yaml.

Die Richtung ist immer ERPNext → Produkt. Jeder schreibende Aufruf läuft über die Warteschlange
„TC Produktauftrag“: wiederholbar (das Produkt erkennt Wiederholungen an der Kundennummer),
mit wachsendem Abstand bei Störungen und ohne doppelte offene Aufträge. Jeder Aufruf steht im
„TC Schnittstellenprotokoll“, ohne Inhalte.

Der Schlüssel des Dienstkontos liegt nie im Repository und nie in der Datenbank. Er kommt aus
dem Container: Umgebungsvariable TC_PRODUKT_SCHLUESSEL, eine Datei (TC_PRODUKT_SCHLUESSEL_DATEI,
etwa ein Docker-Secret) oder site_config.json (tc_produkt_schluessel).
"""

import json
import os
import time

import frappe
import requests
from frappe import _
from frappe.utils import add_to_date, now_datetime

from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import dienst_aktiv, einstellungen

ABSTAND_MINUTEN = [1, 5, 15, 60, 240, 720]  # danach Fehler und Alarm
ZEITLIMIT = 20
ENDGUELTIG = {400, 404, 409, 422}  # Wiederholung ändert nichts
# Falscher oder gesperrter Schlüssel, fremde Adresse: kein Fehler des Auftrags. Er wartet wie bei einer Störung
# und läuft weiter, sobald der Zugang stimmt; die Technik erfährt es sofort, höchstens einmal je Stunde.
ZUGANG = {401, 403}


class ProduktFehler(Exception):
	def __init__(self, status: int, kennung: str, meldung: str):
		super().__init__(f"{status} {kennung}: {meldung}")
		self.status, self.kennung, self.meldung = status, kennung, meldung

	@property
	def endgueltig(self) -> bool:
		return self.status in ENDGUELTIG


# Fehler, die nicht an einem einzelnen Aufruf liegen, sondern daran, dass das Produkt (noch) nicht angebunden ist.
# Die Seiten in App Control nennen dann den Grund statt einer allgemeinen Fehlermeldung.
NICHT_VERBUNDEN = {
	"ausgeschaltet": "Die Verbindung zum Produkt ist ausgeschaltet (Technik → Einstellungen, „Schnittstelle zum Produkt“).",
	"keine_adresse": "In Technik → Einstellungen ist keine Adresse des Produkts eingetragen.",
	"kein_schluessel": "Auf dem Server ist kein Schlüssel für das Dienstkonto des Produkts hinterlegt.",
	"nicht_erreichbar": "Unter {0} antwortet kein Produkt.",
	"zugang": "Das Produkt hat den Schlüssel des Dienstkontos abgelehnt.",
	"keine_schnittstelle": "Das Produkt unter {0} bietet die Schnittstelle für das Backoffice noch nicht an.",
}


def nicht_verbunden(e: "ProduktFehler | None" = None) -> str | None:
	"""Grund, warum das Produkt nicht verbunden ist, als Satz für die Oberfläche; None bei einem fachlichen Fehler.
	Ohne `e`: nur der Schalter in den Einstellungen."""
	if e is None:
		return None if dienst_aktiv("produkt") else _(NICHT_VERBUNDEN["ausgeschaltet"])
	adresse = (einstellungen().get("produkt_url") or "").rstrip("/")
	if e.kennung in ("keine_adresse", "kein_schluessel"):
		return _(NICHT_VERBUNDEN[e.kennung])
	if e.kennung == "nicht_erreichbar" or e.status in (502, 503, 504):
		return _(NICHT_VERBUNDEN["nicht_erreichbar"]).format(adresse)
	if e.status in ZUGANG:
		return _(NICHT_VERBUNDEN["zugang"])
	# Ohne fachliche Kennung im Körper (etwa eine HTML-Seite „nicht gefunden“) gibt es den Aufruf dort nicht.
	if e.status in (404, 405, 501) and e.kennung == "fehler":
		return _(NICHT_VERBUNDEN["keine_schnittstelle"]).format(adresse)
	return None


def schluessel() -> str:
	wert = os.environ.get("TC_PRODUKT_SCHLUESSEL")
	datei = os.environ.get("TC_PRODUKT_SCHLUESSEL_DATEI")
	if not wert and datei and os.path.exists(datei):
		with open(datei, encoding="utf-8") as f:
			wert = f.read().strip()
	wert = wert or frappe.conf.get("tc_produkt_schluessel")
	if not wert:
		raise ProduktFehler(0, "kein_schluessel", "Schlüssel des Dienstkontos fehlt im Container")
	return wert


def aufruf(
	methode: str, pfad: str, daten: dict | None = None, auftrag: str | None = None, params: dict | None = None, kennung: str | None = None
):
	"""Ein Aufruf an das Produkt. Gibt (Status, JSON) zurück oder wirft ProduktFehler.

	Jeder Aufruf trägt die angemeldete Person des Backoffice im Kopf `X-Betreiber` (das Produkt ordnet sie einem
	Betreiberkonto zu; nie aus dem Körper). `kennung` geht als `Idempotency-Key` mit: Ein wiederholter Antrag legt
	nichts doppelt an."""
	basis = (einstellungen().get("produkt_url") or "").rstrip("/")
	if not basis:
		raise ProduktFehler(0, "keine_adresse", "Adresse des Produkts fehlt in den Einstellungen")
	start = time.monotonic()
	status, fehler, inhalt = 0, "", {}
	try:
		antwort = requests.request(
			methode,
			basis + pfad,
			json=daten,
			params=params,
			headers=_kopf(kennung),
			timeout=ZEITLIMIT,
		)
		status = antwort.status_code
		try:
			inhalt = antwort.json() if antwort.content else {}
		except ValueError:
			inhalt = {}
		if status >= 400:
			fehler = inhalt.get("fehler", "fehler") if isinstance(inhalt, dict) else "fehler"
			raise ProduktFehler(status, fehler, (inhalt or {}).get("meldung", "") if isinstance(inhalt, dict) else "")
		return status, inhalt
	except requests.RequestException as e:
		fehler = type(e).__name__
		raise ProduktFehler(0, "nicht_erreichbar", fehler) from None
	finally:
		_protokoll(methode, pfad, status, int((time.monotonic() - start) * 1000), fehler, auftrag)


def _kopf(kennung: str | None = None) -> dict:
	kopf = {"Authorization": f"Bearer {schluessel()}", "Accept": "application/json", "X-Betreiber": frappe.session.user or "Administrator"}
	if kennung:
		kopf["Idempotency-Key"] = kennung
	return kopf


def _protokoll(methode, pfad, status, dauer, fehler, auftrag):
	try:
		frappe.get_doc(
			{
				"doctype": "TC Schnittstellenprotokoll",
				"methode": methode,
				"pfad": pfad[:140],
				"status_code": status,
				"dauer_ms": dauer,
				"fehler": (fehler or "")[:140],
				"auftrag": auftrag,
			}
		).insert(ignore_permissions=True)
	except Exception:
		frappe.log_error(title="TC Schnittstellenprotokoll nicht geschrieben")


# --- Warteschlange -------------------------------------------------------------------------

AUFRUFE = {
	"mandant_anlegen": lambda n: ("POST", "/mandanten", n),
	"einladung": lambda n: ("POST", f"/mandanten/{n['kundennummer']}/einladung", n.get("daten") or {}),
	"paketwechsel": lambda n: ("POST", f"/mandanten/{n['kundennummer']}/paketwechsel", n["daten"]),
	"laufzeit": lambda n: ("PUT", f"/mandanten/{n['kundennummer']}/laufzeit", n["daten"]),
	"einschraenkung": lambda n: ("PUT", f"/mandanten/{n['kundennummer']}/einschraenkung", n["daten"]),
	# BO-20: „Was ist neu?“ (Schlüssel des Eintrags) und geplante Aktualisierung (Schlüssel „wartung“)
	"neuigkeit": lambda n: ("POST", "/neuigkeiten", n["daten"])
	if n["aktion"] == "speichern"
	else ("POST", f"/neuigkeiten/{n['schluessel']}/{n['aktion']}", {}),
	"wartung": lambda n: ("PUT", "/wartung", n["daten"]) if n["aktion"] == "eintragen" else ("DELETE", "/wartung", None),
	# BO-24: gebuchte Rechnung als PDF (das PDF entsteht erst beim Ausführen)
	"rechnung_ablegen": lambda n: frappe.get_attr("tc_backoffice.rechnungsablage.aufruf")(n),
	# Pakete und Smart: Nutzlast erst beim Ausführen aus dem aktuellen Stand der Maske (plattform.py)
	"pakete": lambda n: ("PUT", "/pakete", frappe.get_attr("tc_backoffice.plattform.pakete_nutzlast")(n["ab"])),
	"ki": lambda n: ("PUT", "/ki", frappe.get_attr("tc_backoffice.plattform.ki_nutzlast")()),
	# Plattform-Einstellungen (Regeln, gesperrte Domains, Wetter): je Einstellung ein Schlüssel
	"einstellung": lambda n: frappe.get_attr("tc_backoffice.plattform_einstellungen.aufruf")(n),
	"ki_anweisung": lambda n: frappe.get_attr("tc_backoffice.plattform.anweisung_aufruf")(n),
	"ki_traeger": lambda n: frappe.get_attr("tc_backoffice.plattform.ki_traeger_aufruf")(n),
}
NACH_ERFOLG = {}  # art -> Funktion(auftrag, antwort); Pakete hängen sich an
NACH_FEHLER = {}  # art -> Funktion(auftrag), wenn ein Auftrag endgültig scheitert
# Arten, deren Aufträge je Kundennummer (bzw. Schlüssel) streng nacheinander laufen: Ein Auftrag
# wartet, solange ein älterer offener derselben Art und desselben Schlüssels besteht.
NACHEINANDER = {"neuigkeit", "wartung", "pakete", "ki", "ki_anweisung", "ki_traeger", "einstellung"}


def auftrag_anlegen(art: str, kundennummer: str, nutzlast: dict, kunde: str | None = None, sofort: bool = True) -> str:
	"""Legt einen Auftrag an. Gibt es schon einen offenen derselben Art und Nutzlast, wird er wiederverwendet."""
	text = json.dumps(nutzlast, sort_keys=True, ensure_ascii=False)
	offen = frappe.db.get_value(
		"TC Produktauftrag", {"art": art, "kundennummer": kundennummer, "status": "Offen", "nutzlast": text}, "name"
	)
	if offen:
		return offen
	name = (
		frappe.get_doc(
			{
				"doctype": "TC Produktauftrag",
				"art": art,
				"kundennummer": kundennummer,
				"kunde": kunde,
				"nutzlast": text,
				"status": "Offen",
				"naechster_versuch": now_datetime(),
			}
		)
		.insert(ignore_permissions=True)
		.name
	)
	if sofort:
		frappe.enqueue("tc_backoffice.produkt.auftrag_ausfuehren", name=name, enqueue_after_commit=True, queue="short")
	return name


def auftraege_abarbeiten():
	"""Planer, jede Minute: fällige offene Aufträge ausführen."""
	if not dienst_aktiv("produkt"):
		return
	faellig = frappe.get_all(
		"TC Produktauftrag",
		filters={"status": "Offen", "naechster_versuch": ["<=", now_datetime()]},
		order_by="creation asc",
		pluck="name",
		limit=200,
	)
	for name in faellig:
		auftrag_ausfuehren(name)


def auftrag_ausfuehren(name: str):
	if not dienst_aktiv("produkt"):
		return
	auftrag = frappe.get_doc("TC Produktauftrag", name, for_update=True)
	if auftrag.status != "Offen":
		return
	if auftrag.art in NACHEINANDER and _aelterer_offen(auftrag):
		return
	nutzlast = json.loads(auftrag.nutzlast or "{}")
	methode, pfad, daten = AUFRUFE[auftrag.art](nutzlast)
	auftrag.versuche = (auftrag.versuche or 0) + 1
	try:
		_status, antwort = aufruf(methode, pfad, daten, auftrag=auftrag.name)
	except ProduktFehler as e:
		auftrag.letzter_fehler = f"{e.status} {e.kennung} {e.meldung}"[:500]
		if e.status in ZUGANG and not frappe.cache.get_value("tc_produkt_zugang_gemeldet"):
			frappe.cache.set_value("tc_produkt_zugang_gemeldet", 1, expires_in_sec=3600)
			_alarm(auftrag)
		if e.endgueltig or auftrag.versuche > len(ABSTAND_MINUTEN):
			auftrag.status = "Fehler"
			_alarm(auftrag)
			if auftrag.art in NACH_FEHLER:
				NACH_FEHLER[auftrag.art](auftrag)
		else:
			auftrag.naechster_versuch = add_to_date(now_datetime(), minutes=ABSTAND_MINUTEN[auftrag.versuche - 1])
		auftrag.save(ignore_permissions=True)
		_festschreiben()
		return
	auftrag.status = "Erledigt"
	auftrag.erledigt_am = now_datetime()
	auftrag.antwort = json.dumps(antwort, ensure_ascii=False)[:10000]
	auftrag.letzter_fehler = ""
	auftrag.save(ignore_permissions=True)
	nachher = NACH_ERFOLG.get(auftrag.art)
	if nachher:
		nachher(auftrag, antwort)
	_festschreiben()


def _aelterer_offen(auftrag) -> bool:
	return bool(
		frappe.db.exists(
			"TC Produktauftrag",
			{"art": auftrag.art, "kundennummer": auftrag.kundennummer, "status": "Offen", "creation": ["<", auftrag.creation]},
		)
	)


def _alarm(auftrag):
	from tc_backoffice.meldungen import raven_melden

	raven_melden(_("Schnittstelle zum Produkt: Auftrag {0} ({1}, Kunde {2}) fehlgeschlagen: {3}").format(
		auftrag.name, auftrag.art, auftrag.kundennummer, auftrag.letzter_fehler
	))


@frappe.whitelist()
def erneut_versuchen(name: str):
	frappe.only_for(("System Manager", "TC Technik"))
	auftrag = frappe.get_doc("TC Produktauftrag", name)
	if auftrag.status in ("Fehler", "Offen"):
		auftrag.status = "Offen"
		auftrag.naechster_versuch = now_datetime()
		auftrag.save()
		frappe.enqueue("tc_backoffice.produkt.auftrag_ausfuehren", name=name, enqueue_after_commit=True, queue="short")


# --- Mandant anlegen -----------------------------------------------------------------------


def kundennummer(kunde: str) -> str | None:
	"""Kundennummer zum Produkt = Debitorennummer der eigenen Firma (BO-03)."""
	from tc_backoffice.einrichtung.grunddaten import firma

	return frappe.db.get_value(
		"Party Account", {"parenttype": "Customer", "parent": kunde, "company": firma()}, "debtor_creditor_number"
	)


def mandant_anlegen(
	kunde: str, kurzname: str, paket: str, weg: str, einrichtung_name: str, einrichtung_email: str, anschrift: dict | None = None
) -> str:
	"""`anschrift`: optional die Blöcke `hauptsitz` und `rechtliches` des Vertrags (aus dem Deal, siehe `anschrift_des_deals`)."""
	nummer = kundennummer(kunde)
	if not nummer:
		frappe.throw(_("Kunde {0} hat keine Kundennummer.").format(kunde))
	nutzlast = {
		"kundennummer": nummer,
		"kurzname": kurzname,
		"name": frappe.db.get_value("Customer", kunde, "customer_name"),
		"paket": paket.lower(),
		"weg": weg,
		"einrichtung": {"name": einrichtung_name, "email": einrichtung_email},
	}
	from tc_backoffice.wechsel import laufzeit_ende_des_kunden

	ende = laufzeit_ende_des_kunden(kunde)  # BO-10: Jahresvertrag bringt sein Laufzeitende mit
	if ende:
		nutzlast["laufzeit_ende"] = ende
	nutzlast.update({k: v for k, v in (anschrift or {}).items() if k in ("hauptsitz", "rechtliches") and v})
	return auftrag_anlegen("mandant_anlegen", nummer, nutzlast, kunde=kunde)


# Anschrift und Rechtliches am Deal → Blöcke des Vertrags (wie die Schritte im Fenster „Träger anlegen“ der Plattform)
HAUPTSITZ = {"strasse": "tc_strasse", "plz": "tc_plz", "ort": "tc_ort", "email": "tc_traeger_email", "telefon": "tc_telefon"}
RECHTLICHES = {
	"rechtsform": "tc_rechtsform",
	"vertretungsberechtigt": "tc_vertretungsberechtigt",
	"registergericht": "tc_registergericht",
	"registernummer": "tc_registernummer",
}


def anschrift_des_deals(deal) -> dict:
	"""Nur gefüllte Felder. Ohne vollständige Anschrift (Straße, PLZ, Ort) geht nichts mit: Das Produkt nimmt
	Rechtliches nur zusammen mit dem Hauptsitz, und der Träger trägt beides sonst in der Einrichtung selbst ein."""
	sitz = {k: (deal.get(f) or "").strip() for k, f in HAUPTSITZ.items()}
	if not all(sitz[k] for k in ("strasse", "plz", "ort")):
		return {}
	recht = {k: (deal.get(f) or "").strip() for k, f in RECHTLICHES.items()}
	return {"hauptsitz": {k: v for k, v in sitz.items() if v}, "rechtliches": {k: v for k, v in recht.items() if v}}


def _rechnungsanschrift(kunde: str, deal):
	"""Die Anschrift aus dem Deal wird die erste Rechnungsanschrift des neuen Kunden, mit E-Mail-Adresse für die E-Rechnung."""
	sitz = anschrift_des_deals(deal).get("hauptsitz")
	if not sitz or frappe.db.exists("Dynamic Link", {"parenttype": "Address", "link_doctype": "Customer", "link_name": kunde}):
		return
	from frappe.utils import validate_email_address

	# Die E-Rechnung verlangt eine elektronische Adresse des Käufers und liest sie aus der Rechnungsanschrift; ohne sie
	# bleibt jede Rechnung im Monatslauf als Ausnahme liegen. Deshalb die E-Mail-Adresse des Trägers, sonst die der
	# unterzeichnenden Person (Pflichtfeld am Vertrag). Nur, wenn Frappe sie annimmt: Eine abgelehnte Adresse darf
	# „Gewonnen“ nicht aufhalten.
	mail = validate_email_address(sitz.get("email") or "") or validate_email_address(deal.get("tc_unterzeichner_email") or "")
	frappe.get_doc(
		{
			"doctype": "Address",
			"address_title": frappe.db.get_value("Customer", kunde, "customer_name"),
			"address_type": "Billing",
			"address_line1": sitz["strasse"],
			"pincode": sitz["plz"],
			"city": sitz["ort"],
			"country": "Germany",
			"is_primary_address": 1,
			**({"email_id": mail} if mail else {}),
			"links": [{"link_doctype": "Customer", "link_name": kunde}],
		}
	).insert(ignore_permissions=True)


EINLADUNG_ROLLEN = ("TC Onboarding Support", "TC Geschäftsführung", "TC Technik", "System Manager")


@frappe.whitelist()
def einladung_neu_senden(kunde: str, name: str, email: str) -> str:
	"""Knopf am Kunden: Einladung an eine korrigierte Adresse neu senden (Plan, 2. Onboarding).

	Geht nur, solange die Einladung nicht angenommen ist; das Produkt prüft das zusätzlich (409).
	"""
	frappe.only_for(EINLADUNG_ROLLEN)
	frappe.has_permission("Customer", "write", kunde, throw=True)
	name = (name or "").strip()
	email = (email or "").strip().lower()
	if not name or not frappe.utils.validate_email_address(email):
		frappe.throw(_("Bitte Name und eine gültige E-Mail-Adresse angeben."))
	nummer = kundennummer(kunde)
	if not nummer:
		frappe.throw(_("Kunde {0} hat keine Kundennummer.").format(kunde))
	if frappe.db.get_value("TC Mandantenstatus", {"kunde": kunde}, "einladung") == "angenommen":
		frappe.throw(_("Die Einladung wurde schon angenommen. Die Adresse ändert die Geschäftsführung im Produkt."))
	return auftrag_anlegen(
		"einladung", nummer, {"kundennummer": nummer, "daten": {"name": name, "email": email}}, kunde=kunde
	)


@frappe.whitelist()
def plattform_link(kunde: str) -> str | None:
	"""Knopf „Mandant öffnen“: Adresse des Mandanten in der Plattform (eigene Anmeldung dort)."""
	frappe.has_permission("Customer", "read", kunde, throw=True)
	mandant = frappe.db.get_value("Customer", kunde, "tc_mandant_id")
	vorlage = einstellungen().get("plattform_url") or ""
	if not mandant or "{mandant_id}" not in vorlage:
		return None
	return vorlage.replace("{mandant_id}", requests.utils.quote(str(mandant), safe=""))


def _mandant_angelegt(auftrag, antwort: dict):
	if auftrag.kunde and antwort.get("mandant_id"):
		frappe.db.set_value("Customer", auftrag.kunde, "tc_mandant_id", antwort["mandant_id"], update_modified=False)
	if antwort.get("kundennummer"):
		# BO-13: Der neue Mandant steht sofort im Mandantenstatus (Laufzeitende, Paketstände am Abo)
		from tc_backoffice.abgleich import uebernehmen

		uebernehmen(antwort)


NACH_ERFOLG["mandant_anlegen"] = _mandant_angelegt


def gewonnen(deal):
	"""„Gewonnen“ im Deal: Kunde, Abo (BO-07) und Mandant. Wiederholbar, nichts entsteht doppelt."""
	kunde = frappe.db.get_value("Customer", {"tc_crm_deal": deal.name}, "name")
	if not kunde:
		name = deal.get("organization") or deal.get("organization_name") or deal.name
		kunde = (
			frappe.get_doc(
				{
					"doctype": "Customer",
					"customer_name": name,
					"customer_type": "Company",
					"tc_crm_deal": deal.name,
					"tc_kurzname": deal.get("tc_kurzname"),
					"tc_rechnungsempfaenger": deal.get("tc_rechnungsempfaenger"),
					"tc_zahlungsweg": deal.get("tc_zahlungsweg"),
					# Kundenbetreuer = Besitzer des Deals (Vertrieb sieht Rechnungen eigener Kunden)
					"account_manager": deal.get("deal_owner") if frappe.db.exists("User", deal.get("deal_owner") or "") else None,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		_kontakt(kunde, deal)
		_rechnungsanschrift(kunde, deal)
	abo = frappe.get_attr("tc_backoffice.abo.abo_anlegen") if _hat_abo_modul() else None
	if abo:
		abo(kunde, deal.get("tc_paket"), deal.get("tc_laufzeit") or "Monat", deal.get("tc_startdatum"))
		if deal.get("tc_datenuebernahme"):
			# eigene Rechnung mit Vertragsschluss, nicht im Monatslauf (Plan, Preise)
			frappe.get_attr("tc_backoffice.abo.datenuebernahme_berechnen")(kunde)
	weg = "azav_pilot" if (deal.get("tc_weg") == "AZAV Pilot" or deal.get("tc_datenuebernahme")) else "manuell"
	mandant_anlegen(
		kunde,
		deal.get("tc_kurzname"),
		deal.get("tc_paket"),
		weg,
		deal.get("tc_einrichtung_name"),
		deal.get("tc_einrichtung_email"),
		anschrift_des_deals(deal),
	)
	return kunde


def _hat_abo_modul() -> bool:
	try:
		frappe.get_attr("tc_backoffice.abo.abo_anlegen")
		return True
	except (AttributeError, ImportError, frappe.AppNotInstalledError):
		return False


def _kontakt(kunde: str, deal):
	if not deal.get("tc_unterzeichner_email"):
		return
	vorname, _, nachname = (deal.get("tc_unterzeichner_name") or "").partition(" ")
	frappe.get_doc(
		{
			"doctype": "Contact",
			"first_name": vorname or deal.get("tc_unterzeichner_email"),
			"last_name": nachname,
			"designation": deal.get("tc_unterzeichner_funktion"),
			"email_ids": [{"email_id": deal.tc_unterzeichner_email, "is_primary": 1}],
			"links": [{"link_doctype": "Customer", "link_name": kunde}],
		}
	).insert(ignore_permissions=True)


def _festschreiben():
	"""Commit nach jedem Schritt im Planer; in Tests bleibt alles in der Transaktion des Tests."""
	if not frappe.flags.in_test:
		frappe.db.commit()


# BO-20: bestätigten Stand am Eintrag vermerken (spät geladen, neuigkeiten importiert dieses Modul)
NACH_ERFOLG["neuigkeit"] = lambda auftrag, antwort: frappe.get_attr("tc_backoffice.neuigkeiten.nach_erfolg_neuigkeit")(auftrag, antwort)
NACH_ERFOLG["wartung"] = lambda auftrag, antwort: frappe.get_attr("tc_backoffice.neuigkeiten.nach_erfolg_wartung")(auftrag, antwort)


def _spaet(pfad: str):
	"""Nachbehandlung aus einem anderen Modul, erst beim Aufruf geladen: Ein Worker, der nur dieses
	Modul importiert hat, kennt sie trotzdem."""
	return lambda auftrag, antwort: frappe.get_attr(pfad)(auftrag, antwort)


# BO-10: Stand des Mandanten nach Paketwunsch, Laufzeitende und Einschränkung
NACH_ERFOLG["paketwechsel"] = _spaet("tc_backoffice.wechsel.wechsel_bestaetigt")
NACH_ERFOLG["einschraenkung"] = _spaet("tc_backoffice.wechsel.mandant_bestaetigt")
NACH_ERFOLG["laufzeit"] = _spaet("tc_backoffice.wechsel.mandant_bestaetigt")
# BO-24: Ablage im Produkt an der Rechnung vermerken
NACH_ERFOLG["rechnung_ablegen"] = _spaet("tc_backoffice.rechnungsablage.abgelegt")
# Pakete und Smart: bestätigten Stand in die Masken, Fehler dort anzeigen
for _art, _name in (("pakete", "pakete"), ("ki", "ki"), ("ki_anweisung", "anweisung")):
	NACH_ERFOLG[_art] = _spaet(f"tc_backoffice.plattform.{_name}_bestaetigt")
	NACH_FEHLER[_art] = (lambda pfad: lambda auftrag: frappe.get_attr(pfad)(auftrag))(f"tc_backoffice.plattform.{_name}_fehler")
NACH_ERFOLG["einstellung"] = _spaet("tc_backoffice.plattform_einstellungen.bestaetigt")
NACH_FEHLER["einstellung"] = lambda auftrag: frappe.get_attr("tc_backoffice.plattform_einstellungen.fehler")(auftrag)
