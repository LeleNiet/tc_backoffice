"""Trägerakte in App Control: alles, was die Trägerakte der Plattform (`/plattform/mandanten/{id}`) zeigt und kann.

Seite „Träger“ (tc-traeger) liest Zustand, Einrichtung, Paket und Zahlen aus „TC Mandantenstatus“, den der
Abgleich (abgleich.py) schreibt. Was nur das Produkt kennt (Name, Zeitzone, Weg, Zugang, Prüfpunkte,
Datenübernahme, Nutzung von Smart), holt `akte` bei jedem Öffnen live über GET /mandanten/{kn}/akte; nichts
davon wird im Backoffice gespeichert.

Handlungen laufen wie in der Plattform sofort und mit Rückmeldung (direkter Aufruf, kein Auftrag in der
Warteschlange): Der Betreiber sieht das Ergebnis oder den Fehler des Produkts gleich. Jeder Aufruf steht im
Schnittstellenprotokoll. Zweistufige Handlungen (Vorschau, dann Ausführen) und doppelte Bestätigung beim
Löschen und Zurücksetzen wie in der Plattform. Paketwechsel geht über die Abrechnung (wechsel.py), damit Abo
und Produkt gleich bleiben.
"""

import frappe
from frappe import _

from tc_backoffice import abgleich, produkt
from tc_backoffice.produkt import ProduktFehler

# Handlungen an Trägern: wie „operator.companies.manage“ der Plattform
ROLLEN = ("System Manager", "TC Technik", "TC Onboarding Support")
FEHLERTEXT = {
	"schon_gesperrt": _("Der Träger ist schon gesperrt."),
	"nicht_gesperrt": _("Der Träger ist nicht gesperrt."),
	"kein_testtraeger": _("Nur ein Testträger lässt sich freischalten."),
	"zeitzone_gesperrt": _("Die Zeitzone lässt sich nicht mehr ändern: Der Träger hat schon Daten mit Ortsbezug."),
	"zeitzone_ungueltig": _("Diese Zeitzone ist unbekannt. Bitte geben Sie sie in der Form Europe/Berlin an."),
	"zugang_aktiv": _("Die Person hat ihren Zugang schon eingerichtet."),
	"freigabe_fehlt": _("Für die erste verwaltende Person liegt keine Freigabe vor. Nutzen Sie den Notfallweg."),
	"nicht_noetig": _("Der Träger hat eine verwaltende Person. Eine Wiederherstellung ist nicht nötig."),
	"bestaetigung_falsch": _("Zur Bestätigung bitte den Kurznamen genau eintragen."),
	"stand_veraltet": _("Jemand hat den Träger inzwischen geändert. Bitte laden Sie die Akte neu."),
	"nicht_gefunden": _("Den Träger gibt es im Produkt nicht (mehr)."),
}


def _darf():
	frappe.only_for(ROLLEN)


def _status(name: str):
	doc = frappe.get_doc("TC Mandantenstatus", name)
	doc.check_permission("read")
	return doc


def _rufen(methode: str, pfad: str, daten: dict | None = None):
	try:
		return produkt.aufruf(methode, pfad, daten)[1]
	except ProduktFehler as e:
		text = FEHLERTEXT.get(e.kennung) or e.meldung or e.kennung
		frappe.throw(_("Das Produkt hat abgelehnt: {0}").format(text), title=_("Nicht ausgeführt"))


def _neu_laden(nummer: str):
	"""Zustand, Einrichtung und Paket nach einer Handlung sofort auffrischen (die Akte liest ohnehin live)."""
	try:
		abgleich.einzeln(nummer)
	except ProduktFehler:
		pass


def _kunde_name(kunde: str | None) -> str:
	return (frappe.db.get_value("Customer", kunde, "customer_name") if kunde else None) or ""


@frappe.whitelist()
def liste() -> dict:
	"""Seite „Träger“: alle Träger mit Zustand, Paket, Stand der Einrichtung und Tag der Anlage."""
	frappe.has_permission("TC Mandantenstatus", "read", throw=True)
	zeilen = frappe.get_list(
		"TC Mandantenstatus",
		fields=["name", "kunde", "traeger_name", "kurzname", "zustand", "grund", "paket", "naechstes_paket", "naechstes_ab",
		        "einrichtung_stand", "einrichtung_schritt", "einladung", "creation", "mitarbeitende", "teilnehmende",
		        "standorte_anzahl"],
		order_by="creation desc",
		limit_page_length=0,
	)
	for z in zeilen:
		z["traeger"] = z.traeger_name or _kunde_name(z.kunde) or z.kurzname or z.name
	return {
		"zeilen": zeilen,
		"darf_anlegen": bool(frappe.has_permission("CRM Deal", "create")) if frappe.db.exists("DocType", "CRM Deal") else False,
		"darf_handeln": bool(set(frappe.get_roles()) & set(ROLLEN)),
	}


@frappe.whitelist()
def akte(name: str) -> dict:
	"""Trägerakte: gespeicherter Stand aus dem Abgleich plus die Angaben, die nur das Produkt kennt (live)."""
	doc = _status(name)
	try:
		live = produkt.aufruf("GET", f"/mandanten/{doc.name}/akte")[1] or {}
		fehler = None
	except ProduktFehler as e:
		live, fehler = {}, FEHLERTEXT.get(e.kennung) or e.meldung or e.kennung
	rollen = set(frappe.get_roles())
	from tc_backoffice import wechsel

	kunde = frappe.db.get_value("Customer", doc.kunde, ["customer_name", "tc_ki_aus", "tc_ki_modell"], as_dict=True) if doc.kunde else None
	try:
		antraege = produkt.aufruf("GET", f"/mandanten/{doc.name}/antraege")[1] if live else []
	except ProduktFehler:
		antraege = []
	return {
		"status": doc.as_dict(),
		"akte": live,
		"fehler": fehler,
		"name": (live.get("name") or (kunde and kunde.customer_name) or doc.kurzname or doc.name),
		"kunde": kunde,
		"antraege": antraege,
		"ich": frappe.session.user,
		"rechte": {
			"handeln": bool(rollen & set(ROLLEN)),
			"gefahr": bool(rollen & {"System Manager", "TC Technik"}),
			"paket": bool(rollen & set(wechsel.WUNSCH_ROLLEN)),
			"smart": bool(rollen & {"System Manager", "TC Technik"}),
			"zugang": bool(rollen & set(ZUGANG_ROLLEN)),
		},
		"modelle": [m.get("modell") for m in _modelle()],
	}


def _modelle() -> list:
	import json

	try:
		return json.loads(frappe.db.get_single_value("TC KI Einstellungen", "modelle") or "[]")
	except ValueError:
		return []


@frappe.whitelist(methods=["POST"])
def smart_speichern(name: str, aktiv: int, modell: str | None = None):
	"""Karte „Smart“ der Akte: an/aus und eigenes Modell. Gespeichert am Kunden, von dort ans Produkt (plattform.py)."""
	frappe.only_for(("System Manager", "TC Technik"))
	doc = _status(name)
	if not doc.kunde:
		frappe.throw(_("Der Träger hat noch keinen Kunden im ERP."))
	kunde = frappe.get_doc("Customer", doc.kunde)
	kunde.tc_ki_aus = 0 if int(aktiv) else 1
	kunde.tc_ki_modell = (modell or "").strip()
	kunde.save()


# --- Kopf: Bearbeiten ---------------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def bearbeiten(name: str, traeger_name: str, stand: str, zeitzone: str | None = None):
	"""„Träger bearbeiten“: Name (Tippfehler, Umfirmierung) und Zeitzone. Der Kurzname bleibt."""
	_darf()
	doc = _status(name)
	traeger_name = (traeger_name or "").strip()
	if not traeger_name or len(traeger_name) > 200 or "@" in traeger_name:
		frappe.throw(_("Bitte geben Sie einen Namen bis 200 Zeichen ohne E-Mail-Adresse an."))
	daten = {"name": traeger_name, "stand": stand}
	if zeitzone:
		daten["zeitzone"] = zeitzone.strip()
	alt = doc.traeger_name or _kunde_name(doc.kunde)
	_rufen("PUT", f"/mandanten/{doc.name}/stammdaten", daten)
	doc.add_comment("Info", _("Name geändert: {0} → {1}").format(alt or "", traeger_name) if traeger_name != alt else _("Träger bearbeitet"))
	_neu_laden(doc.name)


# --- Zustand des Trägers ------------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def zustand_aendern(name: str, aktion: str, stand: str, ziel: str | None = None):
	"""Sperren, Entsperren (Ziel aktiv oder test) und Freischalten, wie die Karte „Zustand des Trägers“."""
	_darf()
	if aktion not in ("sperren", "entsperren", "freischalten"):
		frappe.throw(_("Unbekannte Aktion."))
	if aktion == "entsperren" and ziel not in ("aktiv", "test"):
		frappe.throw(_("Bitte wählen Sie den Zustand nach dem Entsperren."))
	doc = _status(name)
	_rufen("POST", f"/mandanten/{doc.name}/zustand", {"aktion": aktion, "ziel": ziel, "stand": stand})
	doc.add_comment("Info", {"sperren": _("Träger gesperrt"), "entsperren": _("Träger entsperrt ({0})").format(ziel), "freischalten": _("Testträger freigeschaltet")}[aktion])
	_neu_laden(doc.name)


# --- Handlungen mit zweiter Person (vier Augen) ---------------------------------------------
# Zugang zurücksetzen, Notfallweg, Einrichtung zurücksetzen, Träger löschen: Person A beantragt und benennt die
# zweite Person, erst deren Bestätigung führt aus. Den Antrag hält das Produkt (wie in der Plattform); die Person
# erkennt es am Kopf X-Betreiber, nie an einer Angabe im Körper.

ANTRAGSARTEN = {
	"notfallweg": _("Notfallweg"),
	"zugang_zuruecksetzen": _("Zugang zurücksetzen"),
	"einrichtung_zuruecksetzen": _("Einrichtung zurücksetzen"),
	"loeschen": _("Träger löschen"),
}
ZUGANG_ROLLEN = ("System Manager", "TC Technik")
FEHLERTEXT.update({
	"own_account": _("Antrag und Bestätigung brauchen zwei verschiedene Personen."),
	"schon_beantragt": _("Für diesen Träger wartet schon ein solcher Antrag."),
	"nicht_angefragt": _("Bestätigen kann nur die angefragte zweite Person."),
	"nicht_antragsteller": _("Abbrechen kann nur die Person, die beantragt hat."),
	"nicht_offen": _("Der Antrag wartet nicht mehr."),
})


def _pdf_base64(datei_url: str) -> str:
	import base64

	datei = frappe.get_doc("File", {"file_url": datei_url})
	datei.check_permission("read")
	inhalt = datei.get_content()
	if isinstance(inhalt, str):
		inhalt = inhalt.encode()
	if not inhalt.startswith(b"%PDF"):
		frappe.throw(_("Bitte laden Sie den Antrag als PDF hoch."))
	return base64.b64encode(inhalt).decode()


@frappe.whitelist(methods=["POST"])
def beantragen(name: str, art: str, zweite_person: str, bestaetigung: str | None = None, grund: str | None = None,
               vertretung: str | None = None, antrag_vom: str | None = None, antrag_pdf: str | None = None,
               registerabgleich: int = 0) -> dict:
	frappe.only_for(ZUGANG_ROLLEN)
	doc = _status(name)
	if art not in ANTRAGSARTEN:
		frappe.throw(_("Unbekannte Handlung."))
	if not zweite_person or zweite_person == frappe.session.user:
		frappe.throw(FEHLERTEXT["own_account"])
	if not frappe.db.get_value("User", zweite_person, "enabled") or not set(frappe.get_roles(zweite_person)) & set(ZUGANG_ROLLEN):
		frappe.throw(_("Die zweite Person braucht ein aktives Konto mit der Rolle Technik oder System Manager."))
	daten = {"art": art, "zweite_person": zweite_person, "grund": (grund or "").strip()[:500] or None}
	if art in ("einrichtung_zuruecksetzen", "loeschen"):
		if (bestaetigung or "").strip() != doc.kurzname:
			frappe.throw(FEHLERTEXT["bestaetigung_falsch"])
		daten["bestaetigung"] = bestaetigung.strip()
	if art == "notfallweg":
		vertretung = (vertretung or "").strip()
		if not vertretung or "@" in vertretung or len(vertretung) > 200 or not antrag_vom or not antrag_pdf or not int(registerabgleich or 0):
			frappe.throw(_("Bitte erfassen Sie den Antrag vollständig: Person, Datum, PDF und Abgleich mit dem Register."))
		if frappe.utils.getdate(antrag_vom) > frappe.utils.getdate(frappe.utils.today()):
			frappe.throw(_("Der Antrag kann nicht in der Zukunft liegen."))
		daten["antrag"] = {"vertretung": vertretung, "datum": str(antrag_vom), "abgeglichen": True, "pdf": _pdf_base64(antrag_pdf)}
	try:
		antwort = produkt.aufruf("POST", f"/mandanten/{doc.name}/antraege", daten, kennung=frappe.generate_hash(length=20))[1]
	except ProduktFehler as e:
		frappe.throw(_("Das Produkt hat abgelehnt: {0}").format(FEHLERTEXT.get(e.kennung) or e.meldung or e.kennung), title=_("Nicht ausgeführt"))
	doc.add_comment("Info", _("{0} beantragt, wartet auf Bestätigung durch {1}").format(ANTRAGSARTEN[art], zweite_person))
	from tc_backoffice import glocke

	glocke.bestaetigung_angefragt(doc.name, doc.traeger_name or _kunde_name(doc.kunde) or doc.kurzname or doc.name,
	                              ANTRAGSARTEN[art], zweite_person, (antwort or {}).get("id") or "")
	return antwort


@frappe.whitelist(methods=["POST"])
def antrag_entscheiden(name: str, antrag: str, aktion: str) -> dict:
	"""„Bestätigen und ausführen“, „Ablehnen“ (zweite Person) oder „Abbrechen“ (antragstellende Person)."""
	import uuid

	frappe.only_for(ZUGANG_ROLLEN)
	if aktion not in ("bestaetigen", "ablehnen", "abbrechen"):
		frappe.throw(_("Unbekannte Aktion."))
	try:
		uuid.UUID(antrag)
	except ValueError:
		frappe.throw(_("Ungültige Kennung."))
	doc = _status(name)
	antwort = _rufen("POST", f"/mandanten/{doc.name}/antraege/{antrag}/{aktion}", {})
	art = ANTRAGSARTEN.get((antwort or {}).get("art"), "")
	doc.add_comment("Info", {"bestaetigen": _("{0} bestätigt und ausgeführt"), "ablehnen": _("{0} abgelehnt"), "abbrechen": _("{0} abgebrochen")}[aktion].format(art))
	from tc_backoffice import glocke

	glocke.antrag_erledigt(doc.name, antrag)
	if aktion == "bestaetigen":
		try:
			abgleich.einzeln(doc.name)
		except ProduktFehler:
			if (antwort or {}).get("art") == "loeschen":
				frappe.db.set_value("TC Mandantenstatus", doc.name, "zustand", "gesperrt")
	return antwort


@frappe.whitelist()
def personen_fuer_freigabe() -> list:
	"""Mögliche zweite Personen: aktive Konten mit Technik oder System Manager, ohne die angemeldete Person."""
	frappe.only_for(ZUGANG_ROLLEN)
	namen = frappe.get_all("Has Role", filters={"role": ("in", ZUGANG_ROLLEN), "parenttype": "User"}, pluck="parent", distinct=True)
	return frappe.get_all(
		"User",
		filters={"name": ("in", [n for n in namen if n not in (frappe.session.user, "Guest")] or ["-"]), "enabled": 1, "user_type": "System User"},
		fields=["name", "full_name"],
		order_by="full_name",
	)


@frappe.whitelist()
def uebernahme_bericht(name: str) -> dict:
	"""„Bericht exportieren“ der Datenübernahme: nur Zähler und Zustände (CSV)."""
	_darf()
	return _rufen("GET", f"/mandanten/{_status(name).name}/uebernahme/bericht")


@frappe.whitelist()
def loeschbestaetigung(name: str) -> dict:
	"""Löschbestätigung eines gelöschten Trägers (für die Unterlagen)."""
	_darf()
	return _rufen("GET", f"/mandanten/{_status(name).name}/loeschbestaetigung")


# --- Zugang der Geschäftsführung ----------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def zugang(name: str, aktion: str) -> dict:
	"""„Link zeigen“ und „Code statt Link“: nur jetzt angezeigt, nie gespeichert."""
	_darf()
	if aktion not in ("link", "code"):
		frappe.throw(_("Unbekannte Aktion."))
	doc = _status(name)
	antwort = _rufen("POST", f"/mandanten/{doc.name}/zugang", {"aktion": aktion})
	doc.add_comment("Info", {"link": _("Einladungslink gezeigt"), "code": _("Einladungscode erzeugt")}[aktion])
	return antwort


@frappe.whitelist(methods=["POST"])
def einladung_erneut(name: str) -> str:
	"""„Einladung erneut senden“ an die bekannte Adresse (Adresse ändern: Knopf am Kunden)."""
	_darf()
	doc = _status(name)
	if doc.einladung == "angenommen":
		frappe.throw(_("Die Einladung wurde schon angenommen."))
	return produkt.auftrag_anlegen("einladung", doc.name, {"kundennummer": doc.name, "daten": {}}, kunde=doc.kunde)


@frappe.whitelist()
def verwaltung_vorschau(name: str) -> dict:
	_darf()
	return _rufen("GET", f"/mandanten/{_status(name).name}/verwaltung")


@frappe.whitelist(methods=["POST"])
def verwaltung_einsetzen(name: str, modus: str, person: str | None = None, email: str | None = None, konto_id: str | None = None):
	"""„Verwaltende Person wiederherstellen“: neues Konto oder vorhandenes Konto des Trägers."""
	_darf()
	doc = _status(name)
	if modus == "neu":
		if not (person or "").strip() or not frappe.utils.validate_email_address((email or "").strip()):
			frappe.throw(_("Bitte Name und eine gültige E-Mail-Adresse angeben."))
		daten = {"modus": "neu", "name": person.strip(), "email": email.strip().lower()}
	elif modus == "vorhanden":
		import uuid

		try:
			uuid.UUID(konto_id or "")
		except ValueError:
			frappe.throw(_("Bitte geben Sie eine gültige Kennung an (36 Zeichen mit Bindestrichen)."))
		daten = {"modus": "vorhanden", "konto_id": konto_id}
	else:
		frappe.throw(_("Unbekannte Auswahl."))
	_rufen("POST", f"/mandanten/{doc.name}/verwaltung", daten)
	doc.add_comment("Info", _("Verwaltende Person eingesetzt"))
	_neu_laden(doc.name)


@frappe.whitelist()
def vorlagen_vorschau(name: str) -> dict:
	_darf()
	return _rufen("GET", f"/mandanten/{_status(name).name}/vorlagenrollen")


@frappe.whitelist(methods=["POST"])
def vorlagen_abgleichen(name: str):
	_darf()
	doc = _status(name)
	_rufen("POST", f"/mandanten/{doc.name}/vorlagenrollen", {})
	doc.add_comment("Info", _("Vorlagenrollen ergänzt"))


# --- Paket des Trägers ----------------------------------------------------------------------


PAKETE = ("basic", "premium", "ultra")


def wechsel_ab(alt: str, neu: str, eingang, laufzeit_ende=None) -> tuple:
	"""Tag, ab dem ein Paketwechsel gilt, nach der Regel des Vertrags (/mandanten/{kn}/paketwechsel).

	Upgrade ab dem Eingang. Downgrade frühestens einen Monat nach Eingang, zur Monatsmitte oder zum Monatsende
	(ab dem 16. oder ab dem 1.); mit Laufzeitende frühestens am Tag danach (dann vorgemerkt). Das Produkt rechnet
	beim Ausführen selbst; hier nur die Vorschau im Fenster. Ergebnis: (Tag, vorgemerkt).
	"""
	from frappe.utils import add_days, add_months, getdate

	eingang = getdate(eingang)
	if PAKETE.index(neu) > PAKETE.index(alt):
		return eingang, False
	frist = getdate(add_months(eingang, 1))
	ab = frist.replace(day=16) if frist.day <= 15 else getdate(add_months(frist.replace(day=1), 1))
	if laufzeit_ende:
		nach = getdate(add_days(laufzeit_ende, 1))
		if ab < nach:
			return nach, True
	return ab, False


def _funktionen_je_paket() -> tuple[dict, dict]:
	"""Zusatzfunktionen je Paket und Bezeichnungen aus „TC Pakete“ (Grundfunktionen bleiben bei jedem Paket)."""
	je = {p: set() for p in PAKETE}
	namen = {}
	if not frappe.db.exists("DocType", "TC Pakete"):
		return je, namen
	for z in frappe.get_single("TC Pakete").funktionen:
		namen[z.funktion] = z.bezeichnung or z.funktion
		for p in PAKETE:
			if z.get(p):
				je[p].add(z.funktion)
	return je, namen


@frappe.whitelist()
def wechsel_vorschau(name: str, paket: str) -> dict:
	"""Fenster „Paket wechseln“: ab wann das neue Paket gilt und welche Funktionen danach ausgeblendet sind."""
	from frappe.utils import nowdate

	_status(name)
	doc = frappe.get_doc("TC Mandantenstatus", name)
	paket = (paket or "").lower()
	if paket not in PAKETE or not doc.paket:
		frappe.throw(_("Bitte wählen Sie ein Paket."))
	ab, vorgemerkt = wechsel_ab(doc.paket, paket, nowdate(), doc.laufzeit_ende)
	je, namen = _funktionen_je_paket()
	weg = sorted(je[doc.paket] - je[paket], key=lambda f: namen.get(f, f).lower())
	return {"ab": str(ab), "vorgemerkt": vorgemerkt, "upgrade": PAKETE.index(paket) > PAKETE.index(doc.paket),
	        "wegfallend": [namen.get(f, f) for f in weg]}


@frappe.whitelist(methods=["POST"])
def paket_wechseln(name: str, paket: str) -> str | dict:
	"""„Paket wechseln“: bei Trägern mit Kunde über das Abo (wechsel.py), damit Rechnung und Produkt gleich bleiben;
	bei Testträgern ohne Kunden direkt im Produkt. Den Tag legt in beiden Fällen die Regel des Vertrags fest."""
	from frappe.utils import nowdate

	from tc_backoffice import wechsel

	frappe.only_for(wechsel.WUNSCH_ROLLEN)
	doc = _status(name)
	paket = (paket or "").lower()
	if paket not in PAKETE:
		frappe.throw(_("Bitte wählen Sie ein Paket."))
	if paket == doc.paket and not doc.naechstes_paket:
		frappe.throw(_("Der Träger hat dieses Paket schon."))
	if doc.kunde:
		return wechsel.wunsch_weitergeben(doc.kunde, paket, abo=wechsel.haupt_abo_des_kunden(doc.kunde))
	if doc.zustand != "test":
		frappe.throw(_("Der Träger hat noch keinen Kunden im ERP. Ein Paket wechselt bei echten Trägern über das Abo."))
	antwort = _rufen("POST", f"/mandanten/{doc.name}/paketwechsel", {"paket": paket, "eingang": nowdate()})
	doc.add_comment("Info", _("Paket {0} ab {1} (Testträger, ohne Abo)").format(paket, (antwort or {}).get("ab")))
	_neu_laden(doc.name)
	return antwort


@frappe.whitelist(methods=["POST"])
def wechsel_zuruecknehmen(name: str, grund: str) -> str:
	"""„Wechsel zurücknehmen“: der Träger behält sein Paket; Grund steht im Verlauf."""
	from tc_backoffice import wechsel

	frappe.only_for(wechsel.WUNSCH_ROLLEN)
	doc = _status(name)
	grund = (grund or "").strip()
	if len(grund) < 3 or len(grund) > 500 or "@" in grund:
		frappe.throw(_("Bitte geben Sie eine Begründung mit 3 bis 500 Zeichen ohne E-Mail-Adresse an."))
	if not doc.naechstes_paket:
		frappe.throw(_("Es ist kein Wechsel geplant."))
	doc.add_comment("Info", _("Geplanten Wechsel zu {0} zurückgenommen: {1}").format(doc.naechstes_paket, grund))
	if doc.kunde:
		return wechsel.wunsch_weitergeben(doc.kunde, doc.paket, abo=wechsel.haupt_abo_des_kunden(doc.kunde))
	from frappe.utils import nowdate

	antwort = _rufen("POST", f"/mandanten/{doc.name}/paketwechsel", {"paket": doc.paket, "eingang": nowdate()})
	_neu_laden(doc.name)
	return antwort


@frappe.whitelist()
def plattform_link(name: str) -> str | None:
	doc = _status(name)
	return produkt.plattform_link(doc.kunde) if doc.kunde else None


# --- Träger anlegen (Testträger) --------------------------------------------------------------

RECHTSFORMEN = ("GmbH", "gGmbH", "e. V.", "UG (haftungsbeschränkt)", "GmbH & Co. KG", "Einzelunternehmen", "Andere")
FEHLERTEXT.update({
	"kurzname_vergeben": _("Diesen Kurznamen gibt es schon."),
	"daten_abweichend": _("Diesen Kurznamen gibt es schon."),
})


def _pflicht(werte: dict, feld: str, text: str, hoechstens: int) -> str:
	wert = (werte.get(feld) or "").strip()
	if not wert:
		frappe.throw(text)
	if len(wert) > hoechstens:
		frappe.throw(_("Höchstens {0} Zeichen.").format(hoechstens))
	return wert


@frappe.whitelist(methods=["POST"])
def anlegen(werte: str | dict) -> dict:
	"""Fenster „Träger anlegen“ in fünf Schritten wie in der Plattform. Direkt im Produkt angelegt werden nur
	Testträger (Hinweisband, keine E-Mails, keine Rechnung). Echte Träger entstehen mit dem Abschluss im CRM
	(„Gewonnen“), damit Kunde, Abo und Rechnung zum Träger passen; das Fenster führt dorthin."""
	import json
	import re

	_darf()
	werte = json.loads(werte) if isinstance(werte, str) else werte
	if werte.get("art") != "test":
		frappe.throw(_("Echte Träger entstehen mit dem Abschluss im CRM („Gewonnen“). Hier legen Sie nur Testträger an."))
	name = _pflicht(werte, "name", _("Bitte füllen Sie dieses Feld aus."), 200)
	if "@" in name:
		frappe.throw(_("Diese Angabe ist nicht gültig. Bitte prüfen Sie sie."))
	kurz = _pflicht(werte, "kurzname", _("Bitte füllen Sie dieses Feld aus."), 40)
	if not re.match(r"^[a-z0-9][a-z0-9-]{2,39}$", kurz):
		frappe.throw(_("3 bis 40 Zeichen: Kleinbuchstaben, Ziffern und Bindestrich."))
	plz = _pflicht(werte, "plz", _("Bitte füllen Sie dieses Feld aus."), 5)
	if not re.match(r"^[0-9]{5}$", plz):
		frappe.throw(_("Bitte 5 Ziffern."))
	email = _pflicht(werte, "email", _("Bitte füllen Sie dieses Feld aus."), 254)
	gf_email = _pflicht(werte, "gf_email", _("Bitte füllen Sie dieses Feld aus."), 254)
	for adresse in (email, gf_email):
		if not frappe.utils.validate_email_address(adresse):
			frappe.throw(_("Bitte eine gültige E-Mail-Adresse."))
	paket = (werte.get("paket") or "").lower()
	if paket not in PAKETE:
		frappe.throw(_("Bitte wählen Sie ein Paket."))
	weg = werte.get("weg")
	if weg not in ("manuell", "azav_pilot"):
		frappe.throw(_("Bitte wählen Sie den Weg der Einrichtung."))
	gf = " ".join(_pflicht(werte, f, _("Bitte füllen Sie dieses Feld aus."), 99) for f in ("gf_vorname", "gf_nachname"))
	if werte.get("rechtsform") and werte["rechtsform"] not in RECHTSFORMEN:
		frappe.throw(_("Diese Angabe ist nicht gültig. Bitte prüfen Sie sie."))
	kundennummer = f"TEST-{kurz}"[:40]
	daten = {
		"kundennummer": kundennummer, "kurzname": kurz, "name": name, "paket": paket, "weg": weg, "test": True,
		"zeitzone": (werte.get("zeitzone") or "Europe/Berlin").strip(),
		"einrichtung": {"name": gf, "email": gf_email},
		"hauptsitz": {"strasse": _pflicht(werte, "strasse", _("Bitte füllen Sie dieses Feld aus."), 200), "plz": plz,
		              "ort": _pflicht(werte, "ort", _("Bitte füllen Sie dieses Feld aus."), 200), "email": email,
		              **({"telefon": werte["telefon"].strip()[:50]} if (werte.get("telefon") or "").strip() else {})},
		"rechtliches": {k: (werte.get(f) or "").strip()[:n] for k, f, n in (
			("rechtsform", "rechtsform", 100), ("vertretungsberechtigt", "vertretung", 1000),
			("registergericht", "registergericht", 100), ("registernummer", "registernummer", 50)) if (werte.get(f) or "").strip()},
	}
	if not daten["rechtliches"]:
		daten.pop("rechtliches")
	try:
		antwort = produkt.aufruf("POST", "/mandanten", daten, kennung=f"anlegen-{kundennummer}")[1] or {}
	except ProduktFehler as e:
		frappe.throw(FEHLERTEXT.get(e.kennung) or e.meldung or e.kennung, title=_("Nicht angelegt"))
	abgleich.uebernehmen(antwort)
	frappe.get_doc("TC Mandantenstatus", kundennummer).add_comment("Info", _("Testträger angelegt"))
	return {"kundennummer": kundennummer, "einladung": antwort.get("einladung") or "erfasst", "email": gf_email}


# --- Übergabe der Daten vor dem Löschen -------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def uebergabe_erfassen(name: str, weg: str, am: str, nachweis: str | None = None) -> dict:
	"""Fenster „Übergabe der Daten erfassen“: Weg (Gesamtexport an die Geschäftsführung oder schriftlicher Verzicht),
	Tag bis heute und wahlweise der Nachweis als PDF. Prüfpunkt beim Löschen, kein Sperrgrund (wie in der Plattform)."""
	from frappe.utils import getdate, nowdate

	frappe.only_for(ZUGANG_ROLLEN)
	doc = _status(name)
	if weg not in ("EXPORT", "VERZICHT"):
		frappe.throw(_("Bitte wählen Sie den Weg der Übergabe."))
	if not am or getdate(am) > getdate(nowdate()):
		frappe.throw(_("Bitte geben Sie den Tag der Übergabe an."))
	daten = {"weg": weg, "am": str(getdate(am))}
	if nachweis:
		daten["nachweis_pdf"] = _pdf_base64(nachweis)
	antwort = _rufen("POST", f"/mandanten/{doc.name}/uebergabe", daten)
	doc.add_comment("Info", _("Übergabe der Daten erfasst: {0} am {1}{2}").format(
		_("Gesamtexport") if weg == "EXPORT" else _("Verzicht"), frappe.utils.formatdate(am), "" if nachweis else _(", Nachweis fehlt")))
	return antwort
