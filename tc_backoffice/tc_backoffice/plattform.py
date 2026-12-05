"""Pakete und Smart (KI im Produkt) im Backoffice pflegen, im Produkt anwenden.

Das Produkt hält den geltenden Stand und wendet ihn an (Funktionen je Paket, Smart je Anfrage). Das
Backoffice ist die Pflegeoberfläche: Masken „TC Paket“, „TC KI Einstellungen“, „TC KI Anweisung“ und
die Felder „Smart“ am Kunden. Jede Änderung läuft als Auftrag über die Warteschlange (BO-08), streng
nacheinander je Art. Die Nutzlast entsteht erst beim Ausführen aus dem aktuellen Stand der Maske; so
bauen zwei schnelle Änderungen nacheinander auf dem jeweils bestätigten Stand des Produkts auf.

Gelesen wird beim Öffnen der Masken, auf Knopfdruck und stündlich. Solange ein Auftrag offen ist,
überschreibt das Lesen nichts, damit keine Änderung verloren geht. Den Schlüssel des Sprachmodells
setzt nur die Plattform; das Backoffice zeigt nur, ob einer hinterlegt ist.
"""

import json
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _
from frappe.utils import now_datetime

from tc_backoffice.produkt import ProduktFehler, aufruf, auftrag_anlegen, kundennummer
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import dienst_aktiv

PAKETE = ("basic", "premium", "ultra")
VORGABE_NAMEN = {"basic": "Basic", "premium": "Premium", "ultra": "Ultra"}
AB = {"Sofort": "sofort", "Ab dem nächsten Monatsersten": "monatserster"}
ANBIETER = {"Claude API": "claude_api", "AWS Bedrock": "bedrock"}
AUFWAND = {"Niedrig": "niedrig", "Mittel": "mittel", "Hoch": "hoch"}
BERATER = {"Aus": "aus", "Claude Opus 5.5": "claude-opus-5-5", "Claude Sonnet 5.5": "claude-sonnet-5-5"}
KI = "TC KI Einstellungen"
# Schlüssel der Aufträge (Feld kundennummer der Warteschlange), je Art genau einer
SCHLUESSEL_PAKETE, SCHLUESSEL_KI, SCHLUESSEL_ANWEISUNGEN = "pakete", "ki", "anweisungen"
# Nur sie ändern Smart je Träger am Kunden (Rechtestufe 1 und Prüfung beim Speichern)
KI_PFLEGE_ROLLEN = ("System Manager", "TC Technik")
UEBERGEBEN, IM_PRODUKT, FEHLER = "Wird übergeben", "Im Produkt", "Fehler"

rueckwaerts = lambda tabelle, wert: next((k for k, v in tabelle.items() if v == wert), None)


def _offen(art: str, schluessel: str) -> bool:
	return bool(frappe.db.exists("TC Produktauftrag", {"art": art, "kundennummer": schluessel, "status": "Offen"}))


def _stand() -> str:
	"""Zeitpunkt in der Nutzlast: Jede Änderung ist ein eigener Auftrag."""
	return now_datetime().isoformat()


def cent(betrag) -> int:
	"""US-Dollar (Currency-Feld) in ganze Cent, kaufmännisch gerundet."""
	return int((Decimal(str(betrag or 0)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def dollar(wert_cent: int) -> Decimal:
	return Decimal(int(wert_cent)) / 100


# --- Pakete ----------------------------------------------------------------------------------


def paket_gespeichert(doc):
	"""TC Paket.on_update: alle drei Pakete ans Produkt (der Vertrag verlangt immer alle drei)."""
	if doc.flags.tc_abgleich:
		return
	for name in PAKETE:
		frappe.db.set_value("TC Paket", name, {"uebergabe": UEBERGEBEN, "letzter_fehler": ""}, update_modified=False)
	return auftrag_anlegen("pakete", SCHLUESSEL_PAKETE, {"ab": AB.get(doc.ab, "sofort"), "stand": _stand()})


def pakete_nutzlast(ab: str) -> dict:
	pakete = []
	for name in PAKETE:
		p = frappe.get_doc("TC Paket", name)
		pakete.append(
			{
				"paket": name,
				"name": p.bezeichnung,
				"beschreibung": p.beschreibung or None,
				"stand": p.stand or 0,
				"zusatzfunktionen": sorted(z.funktion for z in p.funktionen if z.enthalten),
			}
		)
	return {"ab": ab, "pakete": pakete}


def pakete_uebernehmen(antwort: dict, erzwingen: bool = False) -> bool:
	"""Übersicht des Produkts in die drei Masken schreiben. Gibt zurück, ob sich etwas geändert hat."""
	if not erzwingen and _offen("pakete", SCHLUESSEL_PAKETE):
		return False
	namen = {f["schluessel"]: f.get("name") or f["schluessel"] for f in antwort.get("grundfunktionen") or []}
	grund = "\n".join(namen.values())
	katalog = antwort.get("zusatzfunktionen") or []
	geaendert = False
	for eintrag in antwort.get("pakete") or []:
		if eintrag.get("paket") not in PAKETE:
			continue
		doc = _paket_doc(eintrag["paket"])
		ziel = set((eintrag.get("geplant") or eintrag).get("zusatzfunktionen") or [])
		geplant = eintrag.get("geplant")
		werte = {
			"bezeichnung": eintrag.get("name") or VORGABE_NAMEN[eintrag["paket"]],
			"beschreibung": eintrag.get("beschreibung") or "",
			"stand": eintrag.get("stand") or 0,
			"traeger": eintrag.get("traeger") or 0,
			"grundfunktionen": grund,
			"geplant": _("Ab {0}: {1}").format(frappe.format(geplant["ab"], "Date"), ", ".join(geplant["zusatzfunktionen"]) or "-")
			if geplant
			else "",
		}
		zeilen = [
			{"funktion": f["schluessel"], "bezeichnung": f.get("name") or f["schluessel"], "gruppe": f.get("gruppe") or "", "enthalten": int(f["schluessel"] in ziel)}
			for f in katalog
		]
		alt_zeilen = [{k: z.get(k) for k in ("funktion", "bezeichnung", "gruppe", "enthalten")} for z in doc.funktionen]
		if any((doc.get(k) or "") != (v or "") for k, v in werte.items()) or alt_zeilen != zeilen or doc.uebergabe != IM_PRODUKT:
			doc.update(werte)
			doc.set("funktionen", zeilen)
			doc.uebergabe, doc.letzter_fehler = IM_PRODUKT, ""
			geaendert = True
		# Die Wahl „ab“ gilt nur für die eine Änderung; danach wieder „Sofort“
		doc.ab = "Sofort"
		doc.abgeglichen_am = now_datetime()
		doc.flags.tc_abgleich = True
		doc.save(ignore_permissions=True)
	return geaendert


def _paket_doc(name: str):
	if frappe.db.exists("TC Paket", name):
		return frappe.get_doc("TC Paket", name)
	return frappe.get_doc({"doctype": "TC Paket", "paket": name, "bezeichnung": VORGABE_NAMEN[name], "ab": "Sofort"})


def pakete_anlegen():
	"""Einrichtung: die drei Masken, bevor das Produkt je gelesen wurde (ohne Auftrag)."""
	for name in PAKETE:
		if not frappe.db.exists("TC Paket", name):
			doc = _paket_doc(name)
			doc.flags.tc_abgleich = True
			doc.insert(ignore_permissions=True)


def pakete_bestaetigt(auftrag, antwort):
	pakete_uebernehmen(antwort or {}, erzwingen=True)


def pakete_fehler(auftrag):
	for name in PAKETE:
		frappe.db.set_value("TC Paket", name, {"uebergabe": FEHLER, "letzter_fehler": auftrag.letzter_fehler}, update_modified=False)


def pakete_pruefen(doc):
	"""TC Paket.validate: Länge und Reihenfolge Basic ⊆ Premium ⊆ Ultra wie im Produkt."""
	doc.bezeichnung = (doc.bezeichnung or "").strip()
	if not doc.bezeichnung or len(doc.bezeichnung) > 80:
		frappe.throw(_("Der Name ist Pflicht und hat höchstens 80 Zeichen."))
	if len(doc.beschreibung or "") > 500:
		frappe.throw(_("Die Beschreibung hat höchstens 500 Zeichen."))
	if doc.flags.tc_abgleich:
		return
	schluessel = [z.funktion for z in doc.funktionen]
	if len(schluessel) != len(set(schluessel)):
		frappe.throw(_("Jede Funktion steht nur einmal in der Liste."))
	mengen = {}
	for name in PAKETE:
		if name == doc.paket:
			mengen[name] = {z.funktion for z in doc.funktionen if z.enthalten}
		else:
			mengen[name] = set(
				frappe.get_all("TC Paket Funktion", filters={"parent": name, "parenttype": "TC Paket", "enthalten": 1}, pluck="funktion")
			)
	for klein, gross in zip(PAKETE, PAKETE[1:]):
		fehlt = mengen[klein] - mengen[gross]
		if fehlt:
			frappe.throw(
				_("{0} muss in {1} enthalten sein. Fehlt in {1}: {2}").format(
					_name(klein, doc), _name(gross, doc), ", ".join(_bezeichnung(f, doc) for f in sorted(fehlt))
				)
			)


def _name(paket, doc) -> str:
	return doc.bezeichnung if paket == doc.paket else frappe.db.get_value("TC Paket", paket, "bezeichnung") or paket


def _bezeichnung(funktion, doc) -> str:
	return next((z.bezeichnung for z in doc.funktionen if z.funktion == funktion), funktion)


# --- Smart: Einstellungen ------------------------------------------------------------------


def ki_gespeichert(doc):
	"""TC KI Einstellungen.on_update: Einstellungen samt Schalter in einem Aufruf ans Produkt."""
	if doc.flags.tc_abgleich:
		return
	frappe.db.set_single_value(KI, {"uebergabe": UEBERGEBEN, "letzter_fehler": ""})
	return auftrag_anlegen("ki", SCHLUESSEL_KI, {"stand": _stand()})


def ki_pruefen(doc):
	"""TC KI Einstellungen.validate: Fachquellen bereinigen, Modell aus der Liste des Produkts."""
	quellen = []
	for zeile in (doc.fachquellen or "").splitlines():
		zeile = zeile.strip().lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")
		if zeile and zeile not in quellen:
			quellen.append(zeile)
	if len(quellen) > 100:
		frappe.throw(_("Höchstens 100 Fachquellen."))
	doc.fachquellen = "\n".join(quellen)
	doc.modell = (doc.modell or "").strip()
	modelle = [m["modell"] for m in json.loads(doc.modelle or "[]")]
	if modelle and doc.modell not in modelle and not doc.flags.tc_abgleich:
		frappe.throw(_("Das Modell {0} kennt das Produkt nicht. Zulässig: {1}").format(doc.modell, ", ".join(modelle)))
	if doc.anbieter != "AWS Bedrock":
		doc.region = ""
	if (doc.websuchen_je_tag or 0) < 0 or (doc.kostenwarnung or 0) < 0:
		frappe.throw(_("Grenzen dürfen nicht negativ sein."))


def ki_nutzlast() -> dict:
	doc = frappe.get_single(KI)
	return {
		"stand": doc.stand or None,
		"aktiv": bool(doc.aktiv),
		"anbieter": ANBIETER[doc.anbieter],
		"modell": doc.modell,
		"region": (doc.region or "").strip() or None,
		"fachquellen": [q for q in (doc.fachquellen or "").splitlines() if q.strip()],
		"websuchen_je_tag": int(doc.websuchen_je_tag or 0),
		"kostenwarnung_cent": cent(doc.kostenwarnung) if doc.kostenwarnung_an else None,
		"aufwand": AUFWAND[doc.aufwand],
		"berater": BERATER[doc.berater],
	}


def ki_uebernehmen(antwort: dict, erzwingen: bool = False) -> bool:
	if not erzwingen and _offen("ki", SCHLUESSEL_KI):
		return False
	e = antwort.get("einstellungen") or {}
	schluessel = antwort.get("schluessel") or {}
	warnung = e.get("kostenwarnung_cent")
	werte = {
		"aktiv": int(bool(e.get("aktiv"))),
		"anbieter": rueckwaerts(ANBIETER, e.get("anbieter")) or "Claude API",
		"modell": e.get("modell") or "",
		"region": e.get("region") or "",
		"fachquellen": "\n".join(e.get("fachquellen") or []),
		"websuchen_je_tag": int(e.get("websuchen_je_tag") or 0),
		"kostenwarnung_an": int(warnung is not None),
		"kostenwarnung": dollar(warnung) if warnung is not None else 0,
		"aufwand": rueckwaerts(AUFWAND, e.get("aufwand")) or "Mittel",
		"berater": rueckwaerts(BERATER, e.get("berater")) or "Aus",
		"stand": e.get("stand") or "",
		"schluessel_hinweis": (schluessel.get("hinweis") or _("hinterlegt")) if schluessel.get("gesetzt") else _("keiner"),
		"modelle": json.dumps(antwort.get("modelle") or [], ensure_ascii=False),
	}
	doc = frappe.get_single(KI)
	geaendert = any(_ungleich(doc.get(k), v) for k, v in werte.items()) or doc.uebergabe != IM_PRODUKT
	doc.update(werte)
	doc.uebergabe, doc.letzter_fehler, doc.abgeglichen_am = IM_PRODUKT, "", now_datetime()
	doc.flags.tc_abgleich = True
	doc.save(ignore_permissions=True)
	return geaendert


def _ungleich(alt, neu) -> bool:
	if isinstance(neu, (int, float, Decimal)) and not isinstance(neu, bool):
		return Decimal(str(alt or 0)) != Decimal(str(neu))
	return (alt or "") != (neu or "")


def ki_bestaetigt(auftrag, antwort):
	ki_uebernehmen(antwort or {}, erzwingen=True)


def ki_fehler(auftrag):
	frappe.db.set_single_value(KI, {"uebergabe": FEHLER, "letzter_fehler": auftrag.letzter_fehler})


# --- Smart: Anweisungen --------------------------------------------------------------------


def anweisung_pruefen(doc):
	"""TC KI Anweisung.validate: Bearbeitet wird nur der Entwurf."""
	if len(doc.text or "") > 60000:
		frappe.throw(_("Der Text hat höchstens 60.000 Zeichen."))
	if len(doc.notiz or "") > 500:
		frappe.throw(_("Die Notiz hat höchstens 500 Zeichen."))
	if doc.pruefstand:
		try:
			if not isinstance(json.loads(doc.pruefstand), dict):
				raise ValueError
		except ValueError:
			frappe.throw(_("Der Bericht des Prüfstands ist kein JSON-Objekt."))
	if doc.is_new() or doc.flags.tc_abgleich or doc.flags.tc_aktion:
		return
	vorher = doc.get_doc_before_save()
	if vorher and vorher.zustand not in ("Entwurf", "Fehler") and any(doc.has_value_changed(f) for f in ("text", "notiz", "pruefstand")):
		frappe.throw(_("Eine veröffentlichte Fassung bleibt, wie sie ist. Legen Sie eine neue Fassung an."))


def anweisung_loeschen(doc):
	if doc.zustand not in ("Entwurf", "Fehler"):
		frappe.throw(_("Gelöscht wird nur ein Entwurf."))


@frappe.whitelist(methods=["POST"])
def neue_fassung() -> str:
	"""Neuer Entwurf mit dem Text der geltenden Fassung."""
	frappe.has_permission("TC KI Anweisung", "create", throw=True)
	geltend = frappe.db.get_value("TC KI Anweisung", {"geltend": 1}, ["nummer", "text"], as_dict=True)
	doc = frappe.get_doc(
		{
			"doctype": "TC KI Anweisung",
			"text": geltend.text if geltend else "",
			"basis_nummer": geltend.nummer if geltend else 1,
			"zustand": "Entwurf",
		}
	).insert()
	return doc.name


@frappe.whitelist(methods=["POST"])
def veroeffentlichen(name: str) -> str:
	doc = frappe.get_doc("TC KI Anweisung", name)
	doc.check_permission("write")
	if doc.zustand not in ("Entwurf", "Fehler"):
		frappe.throw(_("Veröffentlicht wird nur ein Entwurf."))
	if not doc.pruefstand:
		frappe.throw(_("Es fehlt der Bericht des Prüfstands."))
	doc.zustand, doc.letzter_fehler = "Wird veröffentlicht", ""
	doc.flags.tc_aktion = True
	doc.save()
	daten = {"basis_nummer": doc.basis_nummer or 1, "text": doc.text, "notiz": doc.notiz or None, "pruefstand": json.loads(doc.pruefstand)}
	return auftrag_anlegen("ki_anweisung", SCHLUESSEL_ANWEISUNGEN, {"aktion": "veroeffentlichen", "name": doc.name, "daten": daten, "stand": _stand()})


@frappe.whitelist(methods=["POST"])
def zurueckfallen(name: str) -> str:
	"""Den Text dieser früheren Fassung als neue Fassung veröffentlichen."""
	doc = frappe.get_doc("TC KI Anweisung", name)
	doc.check_permission("write")
	if doc.zustand != "Veröffentlicht" or not doc.nummer or doc.geltend:
		frappe.throw(_("Zurückfallen geht nur auf eine frühere veröffentlichte Fassung."))
	geltend = frappe.db.get_value("TC KI Anweisung", {"geltend": 1}, "nummer") or 1
	daten = {"nummer": doc.nummer, "basis_nummer": geltend}
	return auftrag_anlegen("ki_anweisung", SCHLUESSEL_ANWEISUNGEN, {"aktion": "rueckfall", "name": doc.name, "daten": daten, "stand": _stand()})


def anweisung_aufruf(nutzlast: dict):
	if nutzlast["aktion"] == "veroeffentlichen":
		return "POST", "/ki/anweisungen", nutzlast["daten"]
	return "POST", "/ki/anweisungen/rueckfall", nutzlast["daten"]


def _ergebnis(ergebnis) -> str:
	if not ergebnis:
		return ""
	if "rueckfall_auf" in ergebnis:
		return _("Rückfall auf Fassung {0}").format(ergebnis["rueckfall_auf"])
	if ergebnis.get("gruen"):
		return _("Prüfstand grün: alle Ziele erreicht")
	verfehlt = [k for k, v in (ergebnis.get("pruefungen") or {}).items() if not v]
	return _("Prüfstand nicht grün: {0}").format(", ".join(verfehlt))


def anweisung_bestaetigt(auftrag, antwort):
	nutzlast = json.loads(auftrag.nutzlast or "{}")
	fassung = antwort or {}
	if nutzlast.get("aktion") == "veroeffentlichen" and frappe.db.exists("TC KI Anweisung", nutzlast.get("name")):
		frappe.db.set_value(
			"TC KI Anweisung",
			nutzlast["name"],
			{"zustand": "Veröffentlicht", "nummer": fassung.get("nummer"), "veroeffentlicht_am": now_datetime(), "ergebnis": _ergebnis(fassung.get("ergebnis")), "letzter_fehler": ""},
		)
	try:
		anweisungen_abholen()
	except ProduktFehler:
		pass


def anweisung_fehler(auftrag):
	nutzlast = json.loads(auftrag.nutzlast or "{}")
	if nutzlast.get("aktion") == "veroeffentlichen" and frappe.db.exists("TC KI Anweisung", nutzlast.get("name")):
		frappe.db.set_value("TC KI Anweisung", nutzlast["name"], {"zustand": "Fehler", "letzter_fehler": auftrag.letzter_fehler})


def anweisungen_abholen() -> bool:
	_status, antwort = aufruf("GET", "/ki/anweisungen")
	return anweisungen_uebernehmen(antwort or {})


def anweisungen_uebernehmen(antwort: dict) -> bool:
	geaendert = False
	aktuell = antwort.get("aktuell")
	bekannt = dict(frappe.get_all("TC KI Anweisung", filters={"nummer": [">", 0]}, fields=["nummer", "name"], as_list=True))
	for f in antwort.get("fassungen") or []:
		if f.get("nummer") in bekannt:
			continue
		doc = frappe.get_doc(
			{
				"doctype": "TC KI Anweisung",
				"nummer": f["nummer"],
				"zustand": "Veröffentlicht",
				"text": f.get("text") or "",
				"notiz": f.get("notiz") or (_("Fassung im Code") if f["nummer"] == 1 else ""),
				"ergebnis": _ergebnis(f.get("ergebnis")),
				"veroeffentlicht_am": (f.get("erstellt_am") or "").replace("T", " ")[:19] or None,
			}
		)
		doc.flags.tc_abgleich = True
		doc.insert(ignore_permissions=True)
		bekannt[f["nummer"]] = doc.name
		geaendert = True
	for nummer, name in bekannt.items():
		soll = int(nummer == aktuell)
		if frappe.db.get_value("TC KI Anweisung", name, "geltend") != soll:
			frappe.db.set_value("TC KI Anweisung", name, "geltend", soll, update_modified=False)
			geaendert = True
	return geaendert


# --- Smart je Träger -----------------------------------------------------------------------


def kunde_gespeichert(doc, method=None):
	"""Customer.on_update: Smart an/aus und Modell dieses Trägers ans Produkt."""
	if doc.is_new() or not (doc.has_value_changed("tc_ki_aus") or doc.has_value_changed("tc_ki_modell")):
		return
	vorher = doc.get_doc_before_save()
	if not vorher:
		return
	nummer = kundennummer(doc.name)
	if not nummer or not doc.get("tc_mandant_id"):
		frappe.throw(_("Smart lässt sich erst einstellen, wenn der Mandant im Produkt angelegt ist."))
	return auftrag_anlegen("ki_traeger", nummer, {"kundennummer": nummer, "kunde": doc.name, "stand": _stand()}, kunde=doc.name)


def kunde_pruefen(doc, method=None):
	"""Customer.validate: Smart je Träger ändern nur die Pflegerollen; eigenes Modell nur aus der Liste des Produkts."""
	modell = (doc.get("tc_ki_modell") or "").strip()
	doc.tc_ki_modell = modell
	vorher = doc.get_doc_before_save() if not doc.is_new() else None
	alt = (vorher.get("tc_ki_aus") or 0, vorher.get("tc_ki_modell") or "") if vorher else (0, "")
	if (doc.get("tc_ki_aus") or 0, modell) != alt and frappe.session.user != "Administrator":
		if not set(frappe.get_roles()) & set(KI_PFLEGE_ROLLEN):
			frappe.throw(_("Smart für einen Träger ändert nur die Technik."), frappe.PermissionError)
	if not modell:
		return
	modelle = [m["modell"] for m in json.loads(frappe.db.get_single_value(KI, "modelle") or "[]")]
	if modelle and modell not in modelle:
		frappe.throw(_("Das Modell {0} kennt das Produkt nicht. Zulässig: {1}").format(modell, ", ".join(modelle)))


def ki_traeger_aufruf(nutzlast: dict):
	werte = frappe.db.get_value("Customer", nutzlast["kunde"], ["tc_ki_aus", "tc_ki_modell"], as_dict=True) or {}
	daten = {"aktiv": not werte.get("tc_ki_aus"), "modell": werte.get("tc_ki_modell") or None}
	return "PUT", f"/mandanten/{nutzlast['kundennummer']}/ki", daten


# --- Lesen ---------------------------------------------------------------------------------


@frappe.whitelist()
def abholen(was: str = "alles") -> bool:
	"""Stand aus dem Produkt holen (beim Öffnen einer Maske und auf Knopfdruck). Gibt zurück, ob sich etwas änderte."""
	lesbar = any(frappe.has_permission(d, "read") for d in ("TC Paket", KI, "TC KI Anweisung"))
	if not lesbar:
		frappe.throw(_("Keine Berechtigung."), frappe.PermissionError)
	if not dienst_aktiv("produkt"):
		return False
	geaendert = False
	try:
		if was in ("alles", "pakete"):
			geaendert |= pakete_uebernehmen(aufruf("GET", "/pakete")[1] or {})
		if was in ("alles", "ki"):
			geaendert |= ki_uebernehmen(aufruf("GET", "/ki")[1] or {})
		if was in ("alles", "anweisungen"):
			geaendert |= anweisungen_abholen()
	except ProduktFehler as e:
		if frappe.request:
			frappe.msgprint(_("Das Produkt ist gerade nicht erreichbar ({0}). Angezeigt wird der zuletzt gelesene Stand.").format(e.kennung), indicator="orange")
		return False
	return geaendert


def stuendlich():
	"""Planer: Stand aus dem Produkt, damit Änderungen in der Plattform (Notweg) hier sichtbar werden."""
	if dienst_aktiv("produkt"):
		abholen()
