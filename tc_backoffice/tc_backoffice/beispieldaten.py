"""Beispieldaten für den Testserver (test-office): glaubwürdige deutsche Daten zum Durchklicken.

Aufruf auf dem Server:  bench --site <site> execute tc_backoffice.beispieldaten.anlegen

- Läuft nur, wenn site_config.json `tc_umgebung` = "test" trägt; in der Produktion bricht es sofort ab.
- Wiederholbar: Jeder Abschnitt erkennt seine Datensätze an festen Namen bzw. Adressen und legt nichts doppelt an.
- Nur Fantasienamen, alle Adressen unter der reservierten Endung `.example` (nicht zustellbar), keine echten Personen.
- Kein Versand: E-Mails sind während des Laufs stumm geschaltet; die Versandschalter für Rechnungen, Mahnungen
  und den Lohnbericht werden auf der Test-Site ausgeschaltet (Beispielkunden sollen nie Post bekommen).
- Das Produkt ist nicht angebunden: Aufträge an das Produkt, die dieser Lauf erzeugt, werden abgebrochen,
  damit sie nicht stundenlang wiederholt werden und keine Alarme schreiben.
"""

import random
import zlib
from datetime import date, timedelta
from decimal import Decimal

import frappe
from frappe.utils import add_days, add_months, get_first_day, get_last_day, getdate, now_datetime, nowdate

# .example ist reserviert (RFC 2606) und nie zustellbar; Frappe lehnt .invalid für Konten ab.
DOMAIN = "traeger-beispiel.example"
MERKMAL = "Beispieldaten"  # steht in Bemerkungen, damit sich Beispiel-Belege wiederfinden lassen
EIGENE_MAIL = f"@{DOMAIN}"
ZAHLUNG = "Überweisung zu"  # Anfang der Referenz jedes Beispiel-Zahlungseingangs

# Versandschalter, die auf der Test-Site aus sein müssen
VERSAND_AUS = ("versand_aktiv", "mahnung_versenden", "lohnbericht_aktiv", "eintritt_willkommensmail")


# ---------------------------------------------------------------- Ablauf


def anlegen():
	"""Legt alle Beispieldaten an (wiederholbar) und gibt eine kurze Übersicht aus."""
	_nur_test()
	frappe.set_user("Administrator")
	frappe.flags.mute_emails = True
	frappe.local.conf.mute_emails = 1
	random.seed(4711)  # gleiche Daten bei jedem Lauf
	vorher = set(frappe.get_all("TC Produktauftrag", pluck="name"))
	ergebnis = {"Versandschalter": _versand_aus()}
	frappe.db.commit()
	for titel, schritt in SCHRITTE:
		try:
			ergebnis[titel] = schritt()
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"Beispieldaten: {titel}")
			ergebnis[titel] = "Fehler (siehe Fehlerprotokoll)"
			print(frappe.get_traceback())
	ergebnis["Aufträge an das Produkt abgebrochen"] = _auftraege_abbrechen(vorher)
	frappe.db.commit()
	breite = max(len(t) for t in ergebnis)
	for titel, wert in ergebnis.items():
		print(f"{titel.ljust(breite)}  {wert}")
	return ergebnis


def _nur_test():
	if frappe.conf.get("tc_umgebung") != "test":
		frappe.throw(
			"Beispieldaten nur auf der Test-Site: site_config.json braucht \"tc_umgebung\": \"test\".",
			title="Nicht in dieser Umgebung",
		)


def _versand_aus() -> str:
	doc = frappe.get_single("TC Einstellungen")
	an = [f for f in VERSAND_AUS if doc.meta.has_field(f) and doc.get(f)]
	for feld in an:
		frappe.db.set_single_value("TC Einstellungen", feld, 0)
	frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")
	return "ausgeschaltet: " + ", ".join(an) if an else "waren schon aus"


def _auftraege_abbrechen(vorher: set) -> int:
	neu = frappe.get_all(
		"TC Produktauftrag", filters={"status": "Offen", "name": ["not in", list(vorher) or [""]]}, pluck="name"
	)
	for name in neu:
		frappe.db.set_value(
			"TC Produktauftrag",
			name,
			{"status": "Abgebrochen", "letzter_fehler": f"{MERKMAL}: Testserver ohne angebundenes Produkt"},
			update_modified=False,
		)
	return len(neu)


def _mail(lokal: str) -> str:
	return f"{lokal}{EIGENE_MAIL}"


def _firma() -> str:
	from tc_backoffice.einrichtung.grunddaten import firma

	return firma()


def _heute() -> date:
	return getdate(nowdate())


def _monate_zurueck(anzahl: int) -> list[date]:
	"""Monatserste der letzten `anzahl` abgeschlossenen Monate, ältester zuerst."""
	erster = get_first_day(_heute())
	return [getdate(add_months(erster, -i)) for i in range(anzahl, 0, -1)]


# ---------------------------------------------------------------- Mitarbeitende

# Vorname, Nachname, Geschlecht, Stelle, Rollenprofil, Eintritt (Tage relativ zu heute), Austritt (Tage) oder None
MITARBEITENDE = [
	("Johanna", "Lindqvist", "Female", "Geschäftsführung", "TC Geschäftsführung", -900, None),
	("Maximilian", "Brandtner", "Male", "Geschäftsführung", "TC Geschäftsführung", -900, None),
	("Lena", "Kowalczyk", "Female", "Vertrieb (Account Executive)", "TC Vertrieb (AE)", -420, None),
	("Tobias", "Hartlieb", "Male", "Vertrieb (Account Executive)", "TC Vertrieb (AE)", -200, None),
	("Mira", "Osterkamp", "Female", "Vertrieb (SDR)", "TC SDR", -150, None),
	("Jonas", "Feldmeier", "Male", "Vertrieb (SDR)", "TC SDR", -60, None),
	("Sophie", "Achterberg", "Female", "Buchhaltung", "TC Buchhaltung", -500, None),
	("Paul", "Wendelin", "Male", "Onboarding und Support", "TC Onboarding und Support", -330, None),
	("Clara", "Rosenfeld", "Female", "Onboarding und Support", "TC Onboarding und Support", -95, 24),
	("Felix", "Kranzbühler", "Male", "Technik und Betrieb", "TC Technik und Betrieb", -700, None),
	("Hannah", "Voskamp", "Female", "Personal (HR)", "TC HR", -380, None),
	("Emil", "Strothmann", "Male", "Onboarding und Support", "TC Onboarding und Support", 9, None),
	("Greta", "Wiesenthal", "Female", "Vertrieb (SDR)", "TC SDR", 30, None),
]


def mitarbeitende() -> str:
	firma = _firma()
	neu = 0
	for vorname, nachname, geschlecht, stelle, profil, eintritt, austritt in MITARBEITENDE:
		mail = _mail(f"{_ascii(vorname)}.{_ascii(nachname)}")
		_stelle(stelle, profil)
		if frappe.db.exists("Employee", {"company_email": mail}):
			continue
		geburt = date(1975 + random.randint(0, 25), random.randint(1, 12), random.randint(1, 28))
		doc = frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": vorname,
				"last_name": nachname,
				"gender": geschlecht,
				"date_of_birth": geburt,
				"date_of_joining": add_days(_heute(), eintritt),
				"company": firma,
				"designation": stelle,
				"company_email": mail,
				"prefered_contact_email": "Company Email",
				"status": "Active",
				"cell_number": f"+49 151 {random.randint(1000000, 9999999)}",
			}
		)
		doc.insert(ignore_permissions=True)
		if austritt is not None:
			doc.reload()
			doc.relieving_date = add_days(_heute(), austritt)
			doc.reason_for_leaving = "Eigene Kündigung (Beispiel)"
			doc.save(ignore_permissions=True)
		neu += 1
	gesamt = frappe.db.count("Employee", {"company_email": ["like", f"%{EIGENE_MAIL}"]})
	return f"{gesamt} Mitarbeitende ({neu} neu), Ein- und Austrittslisten je nach Datum"


def _ascii(text: str) -> str:
	ersatz = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue"}
	return "".join(ersatz.get(z, z) for z in text).lower()


def _stelle(name: str, profil: str):
	if frappe.db.exists("Designation", name):
		return
	doc = frappe.get_doc({"doctype": "Designation", "designation_name": name})
	if doc.meta.has_field("tc_rollenprofile") and frappe.db.exists("Role Profile", profil):
		doc.append("tc_rollenprofile", {"rollenprofil": profil})
	doc.insert(ignore_permissions=True)


def _konto(vorname: str, nachname: str) -> str | None:
	"""Frappe-Konto einer Beispielperson (entsteht beim Eintritt), sonst None."""
	mail = _mail(f"{_ascii(vorname)}.{_ascii(nachname)}")
	return mail if frappe.db.exists("User", mail) else None


# ---------------------------------------------------------------- Vertrieb: Leads

# Träger, Vorname, Nachname, Funktion, Quelle, Standorte, Stufe
LEADS = [
	("Lernwerkstatt Elbufer gGmbH", "Katrin", "Mellendorf", "Geschäftsführerin", "Webformular", 2, "Neu"),
	("Bildungsforum Sauerland e. V.", "Ralf", "Ebbinghaus", "Vorstand", "Messe", 4, "Neu"),
	("Akademie Kranichstein GmbH", "Yvonne", "Talheimer", "Leitung Verwaltung", "Telefon", 1, "Neu"),
	("Qualifizierungszentrum Mittelweser UG (haftungsbeschränkt)", "Dirk", "Barkhausen", "Geschäftsführer", "E-Mail", 3, "Neu"),
	("Weiterbildung Hohenlohe GmbH", "Sabine", "Kocherthal", "Qualitätsbeauftragte", "Empfehlung", 2, "Nicht erreicht"),
	("Berufsbildungswerk Seenplatte gGmbH", "Uwe", "Müritzer", "Geschäftsführer", "Messe", 5, "Nicht erreicht"),
	("Kursraum Neckarbogen GmbH", "Anja", "Lauffener", "Bereichsleitung", "Webformular", 1, "Nicht erreicht"),
	("Perspektive Lahntal gGmbH", "Marco", "Weilburger", "Geschäftsführer", "Bestandskunde AZAV Pilot", 3, "Qualifiziert"),
	("Bildungspartner Altmark GmbH", "Heike", "Stendaler", "Prokuristin", "Empfehlung", 2, "Qualifiziert"),
	("Neustart Akademie Vogtland e. V.", "Steffen", "Plauener", "Vorstand", "Telefon", 4, "Qualifiziert"),
	("Sprachschule Fördeblick GmbH", "Inga", "Holtenauer", "Inhaberin", "Webformular", 1, "Aussortiert"),
	("Coachingbüro Wendland", "Bernd", "Lüchower", "Inhaber", "E-Mail", 1, "Aussortiert"),
	("Fahrschule Sonnenhang GmbH", "Petra", "Bergener", "Geschäftsführerin", "Messe", 1, "Aussortiert"),
]


def leads() -> str:
	neu = 0
	sdr = [k for k in (_konto("Mira", "Osterkamp"), _konto("Jonas", "Feldmeier")) if k]
	for i, (traeger, vorname, nachname, funktion, quelle, standorte, stufe) in enumerate(LEADS):
		mail = _mail(f"{_ascii(vorname)}.{_ascii(nachname)}")
		if frappe.db.exists("CRM Lead", {"email": mail}):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"organization": traeger,
				"first_name": vorname,
				"last_name": nachname,
				"email": mail,
				"mobile_no": f"+49 170 {4400000 + i * 3571}",
				"tc_ansprechpartner_funktion": funktion,
				"source": quelle,
				"tc_standorte": standorte,
				"tc_einwilligung_email": "Ja" if i % 4 else "Nein",
				"status": "Neu",
				"lead_owner": sdr[i % len(sdr)] if sdr else None,
			}
		).insert(ignore_permissions=True)
		if stufe == "Qualifiziert":
			doc.update(
				{
					"tc_teilnehmer_ca": 60 + 40 * i,
					"tc_azav_pilot": "Ja" if quelle == "Bestandskunde AZAV Pilot" else "Nein",
					"tc_entscheider": funktion,
					"tc_zeitrahmen": "nächstes Quartal",
				}
			)
		if stufe == "Aussortiert":
			doc.lost_reason = random.choice(["Kein Bedarf", "Funktionsumfang", "Keine Rückmeldung"])
		if stufe != "Neu":
			doc.status = stufe
			doc.save(ignore_permissions=True)
		neu += 1
	gesamt = frappe.db.count("CRM Lead", {"email": ["like", f"%{EIGENE_MAIL}"]})
	return f"{gesamt} Leads ({neu} neu): Neu, Nicht erreicht, Qualifiziert, Aussortiert"


# ---------------------------------------------------------------- Vertrieb: Deals und Kunden

# Träger, Kurzname, Straße, PLZ, Ort, Rechtsform, Unterzeichner, Funktion, Stufe, Paket, Laufzeit,
# Teilnehmer, UE je Teilnehmer, Start (Monate relativ zum laufenden Monat)
DEALS = [
	("Bildungswerk Nordlicht gGmbH", "nordlicht", "Hafenstraße 14", "24103", "Kiel", "gGmbH", "Frauke Ostermann", "Geschäftsführerin", "Gewonnen", "premium", "Jahr", 180, 60, -5),
	("Akademie Rheinbogen GmbH", "rheinbogen", "Am Rheinufer 7", "50668", "Köln", "GmbH", "Thomas Ahrweiler", "Geschäftsführer", "Gewonnen", "ultra", "Jahr", 320, 55, -4),
	("Lernzentrum Isarauen e. V.", "isarauen", "Auenweg 3", "80469", "München", "e. V.", "Claudia Freisinger", "Vorstand", "Gewonnen", "basic", "Monat", 90, 40, -4),
	("Kompetenzschmiede Ruhr GmbH", "kompetenzschmiede", "Zechenplatz 21", "45127", "Essen", "GmbH", "Markus Bochholt", "Geschäftsführer", "Gewonnen", "premium", "Monat", 140, 50, -3),
	("Zukunftswerk Spreewald gGmbH", "zukunftswerk", "Lindenallee 9", "03046", "Cottbus", "gGmbH", "Anke Lübbenau", "Geschäftsführerin", "Gewonnen", "basic", "Monat", 70, 45, -2),
	("Fortbildung Mainfranken GmbH", "mainfranken", "Domstraße 30", "97070", "Würzburg", "GmbH", "Stefan Ochsenfurter", "Geschäftsführer", "Gewonnen", "ultra", "Monat", 210, 50, -1),
	("Bildungsinstitut Bodensee GmbH", "bodensee", "Seepromenade 5", "88045", "Friedrichshafen", "GmbH", "Julia Meersburger", "Geschäftsführerin", "Vertrag", "premium", "Jahr", 160, 50, 1),
	("Arbeit und Bildung Harz gGmbH", "harz", "Marktkirchhof 2", "38640", "Goslar", "gGmbH", "Jens Wernigeroder", "Geschäftsführer", "Vertrag", "basic", "Monat", 80, 40, 1),
	("Qualifizierungswerk Pfalz GmbH", "pfalz", "Weinstraße 44", "67433", "Neustadt an der Weinstraße", "GmbH", "Nadine Deidesheimer", "Prokuristin", "Vertrag", "ultra", "Jahr", 260, 55, 2),
	("Berufskolleg Emsland GmbH", "emsland", "Kanalstraße 18", "49716", "Meppen", "GmbH", "Gerd Papenburger", "Geschäftsführer", "Demo", "premium", "Monat", 120, 45, 2),
	("Weiterbildungszentrum Saar gGmbH", "saar", "Am Staden 11", "66121", "Saarbrücken", "gGmbH", "Monika Völklinger", "Geschäftsführerin", "Demo", "basic", "Monat", 60, 40, 2),
	("Lernhafen Ostfriesland e. V.", "lernhafen", "Deichweg 6", "26721", "Emden", "e. V.", "Hauke Aurich", "Vorstand", "Demo", "premium", "Jahr", 100, 50, 3),
	("Bildungsträger Erzgebirge GmbH", "erzgebirge", "Bergstraße 27", "09456", "Annaberg-Buchholz", "GmbH", "Silke Schwarzenberg", "Geschäftsführerin", "Termin", None, None, 0, 0, 3),
	("Akademie Taunusblick GmbH", "taunusblick", "Feldbergstraße 12", "61348", "Bad Homburg vor der Höhe", "GmbH", "Oliver Königsteiner", "Geschäftsführer", "Termin", None, None, 0, 0, 3),
	("Chancenwerk Uckermark gGmbH", "uckermark", "Prenzlauer Tor 4", "17291", "Prenzlau", "gGmbH", "Birgit Templiner", "Geschäftsführerin", "Termin", None, None, 0, 0, 3),
	("Lernstudio Eifel GmbH", "eifel", "Maarweg 8", "54550", "Daun", "GmbH", "Rainer Gerolsteiner", "Geschäftsführer", "Verloren", "basic", "Monat", 40, 30, 1),
	("Bildungsagentur Lausitz UG (haftungsbeschränkt)", "lausitz", "Spremberger Straße 15", "02977", "Hoyerswerda", "UG (haftungsbeschränkt)", "Kerstin Weißwasser", "Geschäftsführerin", "Verloren", "premium", "Jahr", 110, 45, 1),
]

AE = [("Lena", "Kowalczyk"), ("Tobias", "Hartlieb")]


def _deal_daten(eintrag, i):
	traeger, kurz, strasse, plz, ort, rechtsform, unterzeichner, funktion, stufe, paket, laufzeit, tn, ue, start = eintrag
	heute = _heute()
	termin = add_days(heute, 3 + i) if stufe == "Termin" else add_days(heute, -20 - 3 * i)
	vorname, _, nachname = unterzeichner.partition(" ")
	mail = _mail(f"{_ascii(vorname)}.{_ascii(nachname)}")
	daten = {
		"organization_name": traeger,
		"email": mail,
		"first_name": vorname,
		"last_name": nachname,
		"mobile_no": f"+49 160 {5100000 + i * 4219}",
		"tc_termin": f"{termin} {10 + i % 6}:00:00",
		"tc_termin_art": "Teams" if i % 3 else "Vor Ort",
		"tc_erwartung": random.choice(
			["Weniger Papier bei Anwesenheitslisten", "Schnellere Abrechnung mit der Agentur", "Alle Standorte in einem System", "AZAV-Prüfung ohne Stress"]
		),
		"next_step": "Demo" if stufe == "Termin" else "Nachfassen",
		"tc_naechster_schritt_datum": add_days(heute, 2 + i % 9),
		"tc_strasse": strasse,
		"tc_plz": plz,
		"tc_ort": ort,
		"tc_traeger_email": _mail(f"info.{kurz}"),
		"tc_telefon": f"0{random.randint(200, 999)} {random.randint(100000, 999999)}",
		"tc_rechtsform": rechtsform,
		"tc_vertretungsberechtigt": unterzeichner,
		"tc_registergericht": f"Amtsgericht {ort.split()[0]}",
		"tc_registernummer": f"HRB {random.randint(1000, 39999)}",
	}
	if paket:
		daten.update({"tc_paket": paket, "tc_laufzeit": laufzeit, "tc_teilnehmer": tn, "tc_ue_je_teilnehmer": ue})
	if stufe in ("Demo", "Vertrag", "Gewonnen", "Verloren"):
		daten.update(
			{
				"tc_einwaende": random.choice(["Preis im Vergleich zu heute", "Aufwand der Umstellung", "Keine"]),
				"tc_wettbewerber": random.choice(["keiner", "Excel und Papier", "anderes Verwaltungsprogramm"]),
				"tc_entscheidungsweg": "Geschäftsführung entscheidet, Qualitätsbeauftragte berät",
			}
		)
	if stufe in ("Vertrag", "Gewonnen"):
		erster = get_first_day(add_months(heute, start))
		daten.update(
			{
				"tc_rechnungsempfaenger": "Zentral",
				"tc_unterzeichner_name": unterzeichner,
				"tc_unterzeichner_funktion": funktion,
				"tc_unterzeichner_email": mail,
				"tc_vertretung_geprueft": 1,
				"tc_einrichtung_name": unterzeichner,
				"tc_einrichtung_email": mail,
				"tc_startdatum": erster,
				"tc_zahlungsweg": "Überweisung",
				"tc_kurzname": kurz,
			}
		)
	if stufe == "Verloren":
		daten.update({"lost_reason": random.choice(["Preis", "Zeitpunkt", "Wettbewerber"]), "tc_wiedervorlage": add_months(heute, 6)})
	return daten


def deals() -> str:
	neu = 0
	besitzer = [k for k in (_konto(*p) for p in AE) if k]
	for i, eintrag in enumerate(DEALS):
		traeger, stufe = eintrag[0], eintrag[8]
		if frappe.db.exists("CRM Deal", {"organization_name": traeger}) or frappe.db.exists("CRM Deal", {"organization": traeger}):
			continue
		daten = _deal_daten(eintrag, i)
		doc = frappe.get_doc({"doctype": "CRM Deal", "status": "Termin", **daten})
		if besitzer:
			doc.deal_owner = besitzer[i % len(besitzer)]
		doc.insert(ignore_permissions=True)
		reihe = {"Termin": [], "Demo": ["Demo"], "Vertrag": ["Demo", "Vertrag"], "Gewonnen": ["Demo", "Vertrag", "Gewonnen"], "Verloren": ["Demo", "Verloren"]}
		for naechste in reihe[stufe]:
			doc.reload()
			doc.status = naechste
			doc.save(ignore_permissions=True)
		neu += 1
	gesamt = frappe.db.count("CRM Deal", {"organization_name": ["in", [d[0] for d in DEALS]]})
	kunden = len(_beispielkunden())
	return f"{gesamt} Deals ({neu} neu): Termin, Demo, Vertrag, Gewonnen, Verloren; {kunden} Kunden mit Abo aus „Gewonnen“"


def _beispielkunden() -> list[dict]:
	"""Kunden aus gewonnenen Beispiel-Deals mit Haupt-Abo, Paket und Start."""
	kunden = []
	for eintrag in DEALS:
		if eintrag[8] != "Gewonnen":
			continue
		deal = frappe.db.get_value("CRM Deal", {"organization_name": eintrag[0]}, "name") or frappe.db.get_value(
			"CRM Deal", {"organization": eintrag[0]}, "name"
		)
		kunde = deal and frappe.db.get_value("Customer", {"tc_crm_deal": deal}, "name")
		if not kunde:
			continue
		from tc_backoffice.wechsel import haupt_abo_des_kunden

		kunden.append(
			frappe._dict(
				kunde=kunde,
				name=eintrag[0],
				paket=eintrag[9],
				laufzeit=eintrag[10],
				teilnehmer=eintrag[11],
				ue=eintrag[12],
				start=getdate(get_first_day(add_months(_heute(), eintrag[13]))),
				abo=haupt_abo_des_kunden(kunde),
			)
		)
	return kunden


def abos() -> str:
	"""Abo-Zeitraum auf den laufenden Monat setzen: Die Vormonate stellt der nächste Schritt als Rechnungen aus,
	ERPNext soll sie nicht noch einmal als leere Entwürfe nachholen."""
	anfang, ende = get_first_day(_heute()), get_last_day(_heute())
	zaehler = {}
	for k in _beispielkunden():
		if not k.abo:
			continue
		frappe.db.set_value("Subscription", k.abo, {"current_invoice_start": anfang, "current_invoice_end": ende}, update_modified=False)
		zaehler[k.paket.capitalize()] = zaehler.get(k.paket.capitalize(), 0) + 1
	# Ein Monatskunde hat gekündigt (zum frühestmöglichen Termin)
	gekuendigt = next((k for k in _beispielkunden() if k.laufzeit == "Monat" and k.abo and k.start < get_first_day(_heute())), None)
	hinweis = ""
	if gekuendigt and not frappe.db.get_value("Subscription", gekuendigt.abo, "tc_kuendigung_zum"):
		from tc_backoffice.abo import kuendigen

		zum = kuendigen(gekuendigt.abo, eingang=str(add_days(_heute(), -3)))["zum"]
		hinweis = f"; {gekuendigt.name} hat zum {frappe.format(zum, 'Date')} gekündigt"
	return ", ".join(f"{n}× {p}" for p, n in sorted(zaehler.items())) + hinweis


# ---------------------------------------------------------------- Rechnungen, Zahlungen, Mahnungen


def _zweiter_werktag(monatserster: date) -> date:
	tag, werktage = monatserster, 0
	while True:
		if tag.weekday() < 5:
			werktage += 1
			if werktage == 2:
				return tag
		tag += timedelta(days=1)


def rechnungen() -> str:
	"""Abgeschlossene Monate wie im Monatslauf: Den Entwurf aus dem Abo (Grundgebühr) ergänzen um die UE-Zeile,
	Rechnungsdatum am 2. Werktag des Folgemonats, dann buchen. Fehlt ein Entwurf, entsteht er hier."""
	from tc_backoffice.abo import nachlass_am
	from tc_backoffice.abrechnung import einzelpreis, listenpreis
	from tc_backoffice.einrichtung.grunddaten import PAKET_ARTIKEL, PREISLISTE

	neu = 0
	diesen_monat = get_first_day(_heute())
	for k in _beispielkunden():
		for monat in _monate_zurueck(6):
			if monat < k.start or monat >= diesen_monat:
				continue
			bis = getdate(get_last_day(monat))
			datum = _zweiter_werktag(add_days(bis, 1))
			if datum > _heute():
				continue
			filter_ = {"customer": k.kunde, "from_date": monat, "is_return": 0}
			if frappe.db.exists("Sales Invoice", {**filter_, "docstatus": 1}):
				continue
			name = frappe.db.get_value("Sales Invoice", {**filter_, "docstatus": 0}, "name")
			if name:
				doc = frappe.get_doc("Sales Invoice", name)
			else:
				doc = frappe.get_doc(
					{
						"doctype": "Sales Invoice",
						"customer": k.kunde,
						"company": _firma(),
						"from_date": monat,
						"to_date": bis,
						"subscription": k.abo,
						"selling_price_list": PREISLISTE,
						"items": [],
					}
				)
			ue = round(k.teilnehmer * k.ue * random.uniform(0.85, 1.1), 2)
			artikel = PAKET_ARTIKEL[k.paket]
			liste = listenpreis(artikel, doc.selling_price_list or PREISLISTE)
			nachlass = Decimal(str(nachlass_am(k.abo, monat) or 0))
			doc.append(
				"items",
				{
					"item_code": artikel,
					"description": f"Unterrichtseinheiten {k.paket.capitalize()}, Leistungszeitraum {monat.strftime('%m/%Y')}",
					"qty": ue,
					"uom": "UE",
					"stock_uom": "UE",
					"conversion_factor": 1,
					"price_list_rate": float(liste),
					"discount_percentage": float(nachlass),
					"rate": float(einzelpreis(liste, nachlass)),
				},
			)
			doc.set_posting_time = 1
			doc.posting_date = datum
			doc.due_date = add_days(datum, 14)
			doc.set("payment_schedule", [])
			doc.remarks = f"{MERKMAL}: Nutzung {monat.strftime('%m/%Y')}"
			if not doc.taxes:
				steuer = frappe.db.get_value("Sales Taxes and Charges Template", {"company": _firma(), "is_default": 1}, "name")
				if steuer:
					doc.taxes_and_charges = steuer
					doc.set_taxes()
			doc.flags.ignore_permissions = True
			doc.save()
			doc.submit()
			neu += 1
	gesamt = frappe.db.count("Sales Invoice", {"remarks": ["like", f"{MERKMAL}%"], "is_return": 0, "docstatus": 1})
	return f"{gesamt} gebuchte Rechnungen ({neu} neu) für die abgeschlossenen Monate"


def zahlungen() -> str:
	"""Ältere Rechnungen bezahlt, die jüngsten teils offen; zwei Kunden zahlen schleppend (für Mahnungen)."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	saeumig = {k.kunde for k in _beispielkunden()[1:3]}
	neu = 0
	for name, kunde, datum, faellig in frappe.get_all(
		"Sales Invoice",
		filters={"remarks": ["like", f"{MERKMAL}%"], "is_return": 0, "docstatus": 1, "outstanding_amount": [">", 0]},
		fields=["name", "customer", "posting_date", "due_date"],
		order_by="posting_date asc",
		as_list=True,
	):
		juengste = getdate(datum) >= getdate(add_days(_heute(), -40))
		if kunde in saeumig and getdate(datum) >= getdate(add_days(_heute(), -75)):
			continue  # bleibt offen und wird gemahnt
		if juengste and zlib.crc32(name.encode()) % 2:
			continue  # noch nicht fällig oder gerade fällig
		bezahlt = min(add_days(datum, random.randint(5, 13)), _heute())
		pe = get_payment_entry("Sales Invoice", name)
		pe.posting_date = bezahlt
		pe.reference_no = f"{ZAHLUNG} {name}"
		pe.reference_date = bezahlt
		pe.remarks = f"{MERKMAL}: Zahlungseingang zu {name}"
		pe.flags.ignore_permissions = True
		pe.insert()
		pe.submit()
		neu += 1
	gesamt = frappe.db.count("Payment Entry", {"reference_no": ["like", f"{ZAHLUNG}%"], "docstatus": 1})
	offen = frappe.db.count("Sales Invoice", {"remarks": ["like", f"{MERKMAL}%"], "docstatus": 1, "outstanding_amount": [">", 0], "is_return": 0})
	return f"{gesamt} Zahlungseingänge ({neu} neu), {offen} Rechnungen offen"


def gutschriften() -> str:
	"""Eine Rechnungskorrektur unter der Freigabegrenze: zu viel berechnete UE."""
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

	if frappe.db.exists("Sales Invoice", {"remarks": ["like", f"{MERKMAL}: Korrektur%"], "is_return": 1, "docstatus": 1}):
		return "1 Gutschrift (schon vorhanden)"
	rechnung = frappe.get_all(
		"Sales Invoice",
		filters={"remarks": ["like", f"{MERKMAL}%"], "is_return": 0, "docstatus": 1, "outstanding_amount": [">", 0]},
		order_by="posting_date desc",
		pluck="name",
		limit=1,
	)
	if not rechnung:
		return "keine passende Rechnung"
	doc = make_sales_return(rechnung[0])
	zeile = next(z for z in doc.items if z.item_code.startswith("UE-"))
	doc.set("items", [zeile])
	zeile.idx = 1
	zeile.qty = -round(min(abs(zeile.qty), 300 / (zeile.rate or 1)), 2)  # rund 300 € netto, unter der Freigabegrenze
	doc.set("payment_schedule", [])
	doc.posting_date = _heute()
	doc.set_posting_time = 1
	doc.remarks = f"{MERKMAL}: Korrektur, doppelt gemeldete UE an einem Standort"
	doc.flags.ignore_permissions = True
	doc.insert()
	doc.submit()
	return f"1 Gutschrift zu {rechnung[0]} über {frappe.format(abs(doc.grand_total), 'Currency')}"


def mahnungen() -> str:
	"""Für überfällige Beispielrechnungen die passende Stufe (Erinnerung, 1. und 2. Mahnung), gebucht, nicht versendet."""
	from tc_backoffice import mahnung

	neu = 0
	for name, faellig in frappe.get_all(
		"Sales Invoice",
		filters={
			"remarks": ["like", f"{MERKMAL}%"],
			"is_return": 0,
			"docstatus": 1,
			"outstanding_amount": [">", 0],
			"due_date": ["<", _heute()],
		},
		fields=["name", "due_date"],
		order_by="due_date asc",
		as_list=True,
	):
		tage = (_heute() - getdate(faellig)).days
		ziel = 3 if tage > 30 else 2 if tage > 16 else 1
		vorhanden = len(mahnung._mahnungen(name, 1))
		for stufe in range(vorhanden + 1, ziel + 1):
			tag = add_days(faellig, {1: 1, 2: 15, 3: 29}[stufe])
			doc = frappe.get_doc("Dunning", mahnung.mahnung_anlegen(name, stufe, heute=tag))
			if doc.docstatus == 0:
				doc.flags.ignore_permissions = True
				doc.submit()
			neu += 1
	gesamt = frappe.db.count("Dunning", {"docstatus": 1})
	return f"{gesamt} gebuchte Mahnungen ({neu} neu), nicht versendet"


# ---------------------------------------------------------------- Bank

AUSGABEN = [
	("Hetzner Online GmbH (Beispiel)", "Server Rechnung", 61.88),
	("Bürogemeinschaft Hafenkante (Beispiel)", "Miete Büro", 1450.00),
	("Telefonanbieter (Beispiel)", "Telefon und Internet", 89.90),
	("Bürobedarf Versand (Beispiel)", "Büromaterial", 134.27),
	("Versicherung Musterhaus (Beispiel)", "Betriebshaftpflicht", 212.50),
]


def bank() -> str:
	"""Kontobewegungen auf dem Geschäftskonto: Zahlungseingänge der Beispielkunden und laufende Ausgaben, nicht abgeglichen."""
	konto = frappe.db.get_value("Bank Account", {"is_company_account": 1, "company": _firma()}, "name")
	if not konto:
		return "kein Bankkonto der Firma"
	neu = 0
	for pe in frappe.get_all(
		"Payment Entry",
		filters={"reference_no": ["like", f"{ZAHLUNG}%"], "docstatus": 1},
		fields=["name", "posting_date", "paid_amount", "party_name", "reference_no"],
	):
		kennung = f"BSP-{pe.name}"
		if frappe.db.exists("Bank Transaction", {"transaction_id": kennung}):
			continue
		_umsatz(konto, kennung, pe.posting_date, einzahlung=pe.paid_amount, partei=pe.party_name, text=pe.reference_no)
		neu += 1
	for monat in _monate_zurueck(3):
		for j, (partei, text, betrag) in enumerate(AUSGABEN):
			kennung = f"BSP-A-{monat.strftime('%Y%m')}-{j}"
			if frappe.db.exists("Bank Transaction", {"transaction_id": kennung}):
				continue
			_umsatz(konto, kennung, add_days(monat, 2 + j * 3), auszahlung=betrag, partei=partei, text=f"{text} {monat.strftime('%m/%Y')}")
			neu += 1
	gesamt = frappe.db.count("Bank Transaction", {"transaction_id": ["like", "BSP-%"]})
	return f"{gesamt} Kontobewegungen auf {konto} ({neu} neu), offen zum Abgleich"


def _umsatz(konto, kennung, datum, einzahlung=0, auszahlung=0, partei="", text=""):
	doc = frappe.get_doc(
		{
			"doctype": "Bank Transaction",
			"date": datum,
			"bank_account": konto,
			"company": _firma(),
			"deposit": einzahlung,
			"withdrawal": auszahlung,
			"currency": "EUR",
			"description": f"{partei} {text}".strip(),
			"bank_party_name": partei,
			"reference_number": text,
			"transaction_id": kennung,
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()


# ---------------------------------------------------------------- Arbeitszeit


def arbeitszeit() -> str:
	"""Tageszettel (Working Time) der letzten zwei Wochen für alle Beispiel-Mitarbeitenden im Dienst, gebucht."""
	if not frappe.db.exists("DocType", "Working Time"):
		return "App Arbeitszeit fehlt"
	heute = _heute()
	neu = 0
	for ma in frappe.get_all(
		"Employee",
		filters={"company_email": ["like", f"%{EIGENE_MAIL}"], "status": "Active", "date_of_joining": ["<", add_days(heute, -14)]},
		fields=["name", "relieving_date"],
	):
		for tage in range(14, 0, -1):
			tag = getdate(add_days(heute, -tage))
			if tag.weekday() >= 5 or frappe.db.exists("Working Time", {"employee": ma.name, "date": tag, "docstatus": ["<", 2]}):
				continue
			beginn = random.choice([7 * 60 + 45, 8 * 60, 8 * 60 + 15, 8 * 60 + 30, 9 * 60])
			ende = beginn + 8 * 60 + 30 + random.choice([0, 0, 30, 45])  # 30 Minuten Pause, höchstens 8¾ Stunden Arbeit
			doc = frappe.get_doc(
				{
					"doctype": "Working Time",
					"employee": ma.name,
					"date": tag,
					"time_logs": [
						{"from_time": _uhr(beginn), "note": random.choice(["Kundentermine vorbereitet", "E-Mails und Rückrufe", "Abstimmung im Team"])},
						{"from_time": _uhr(beginn + 4 * 60), "is_break": 1},
						{
							"from_time": _uhr(beginn + 4 * 60 + 30),
							"to_time": _uhr(ende),
							"note": random.choice(["Tickets bearbeitet", "Angebote geschrieben", "Buchhaltung", "Einarbeitung"]),
						},
					],
				}
			)
			doc.insert(ignore_permissions=True)
			doc.submit()
			neu += 1
	gesamt = frappe.db.count("Working Time", {"employee": ["in", _beispiel_mitarbeitende()], "docstatus": 1})
	return f"{gesamt} Tageszettel ({neu} neu), letzte zwei Wochen"


def _uhr(minuten: int) -> str:
	return f"{minuten // 60:02d}:{minuten % 60:02d}:00"


def _beispiel_mitarbeitende() -> list[str]:
	return frappe.get_all("Employee", filters={"company_email": ["like", f"%{EIGENE_MAIL}"]}, pluck="name") or [""]


# ---------------------------------------------------------------- Helpdesk

# Betreff, Art, Priorität, Status, Beschreibung
TICKETS = [
	("Anwesenheitsliste lässt sich nicht als PDF speichern", "Fehler", "High", "Open", "Beim Klick auf „Als PDF“ passiert nichts. Standort Hauptsitz, Kurs Lager und Logistik."),
	("Frage zur Rechnung des Vormonats", "Rechnung", "Medium", "Replied", "Auf der Rechnung stehen mehr Unterrichtseinheiten als erwartet. Können Sie das prüfen?"),
	("Neuen Standort anlegen", "Frage", "Medium", "Resolved", "Wir eröffnen im Januar einen zweiten Standort. Wie legen wir ihn an?"),
	("Wunsch: Export für die Agentur für Arbeit", "Wunsch", "Low", "Open", "Ein Export der Teilnahmezeiten im Format der Agentur würde uns viel Zeit sparen."),
	("Kündigung zum nächstmöglichen Termin", "Kündigung", "Medium", "Paused", "Wir möchten unseren Vertrag kündigen. Bitte bestätigen Sie uns das Datum."),
	("Zugang für neue Mitarbeiterin", "Frage", "Low", "Closed", "Bitte erklären Sie uns, wie wir eine neue Kollegin einladen."),
	("Fehlermeldung beim Import der Teilnehmerliste", "Fehler", "Urgent", "Open", "Der Import bricht bei Zeile 12 mit einer Meldung ab. Die Datei ist im Format der Vorlage."),
	("Rechnungsanschrift ändern", "Rechnung", "Low", "Resolved", "Unsere Anschrift hat sich geändert. Bitte ab der nächsten Rechnung die neue verwenden."),
	("Schulung für das Team gewünscht", "Wunsch", "Medium", "Replied", "Können Sie für unser Team eine kurze Einführung per Teams anbieten?"),
	("Smart schlägt falsche Kursnummer vor", "Fehler", "Medium", "Paused", "Bei der Kursanlage schlägt Smart eine Nummer vor, die es schon gibt."),
]


def tickets() -> str:
	if not frappe.db.exists("DocType", "HD Ticket"):
		return "Helpdesk fehlt"
	kunden = _beispielkunden()
	if not kunden:
		return "keine Beispielkunden"
	status_da = set(frappe.get_all("HD Ticket Status", pluck="name")) if frappe.db.exists("DocType", "HD Ticket Status") else set()
	neu = 0
	for i, (betreff, art, prio, status, text) in enumerate(TICKETS):
		if frappe.db.exists("HD Ticket", {"subject": betreff}):
			continue
		k = kunden[i % len(kunden)]
		absender = frappe.db.get_value("CRM Deal", {"organization_name": k.name}, "email") or _mail("kunde")
		hd_kunde = frappe.db.get_value("HD Customer", {"erpnext_customer": k.kunde}, "name")
		doc = frappe.get_doc(
			{
				"doctype": "HD Ticket",
				"subject": betreff,
				"description": f"<p>{text}</p>",
				"raised_by": absender,
				"ticket_type": art if frappe.db.exists("HD Ticket Type", art) else None,
				"priority": prio if frappe.db.exists("HD Ticket Priority", prio) else None,
				"customer": hd_kunde,
				"tc_mandant": frappe.db.get_value("Customer", k.kunde, "tc_kurzname"),
				"opening_date": add_days(_heute(), -(len(TICKETS) - i)),
			}
		)
		doc.insert(ignore_permissions=True)
		if status != "Open" and (not status_da or status in status_da):
			frappe.db.set_value("HD Ticket", doc.name, "status", status)
		neu += 1
	gesamt = frappe.db.count("HD Ticket", {"subject": ["in", [t[0] for t in TICKETS]]})
	return f"{gesamt} Tickets ({neu} neu): offen, beantwortet, pausiert, gelöst, geschlossen"


# ---------------------------------------------------------------- Was ist neu, geplante Aktualisierung

NEUIGKEITEN = [
	("Neu", "Anwesenheit per Tablet erfassen", "Teilnehmende können sich jetzt am Tablet im Kursraum an- und abmelden. Die Liste füllt sich von selbst.", "veroeffentlichen"),
	("Verbessert", "Schnellere Suche in der Teilnehmerliste", "Die Suche zeigt Treffer schon beim Tippen und findet auch Teile von Namen.", "veroeffentlichen"),
	("Behoben", "Datum in der Kursübersicht", "In der Kursübersicht stand bei manchen Kursen das Enddatum einen Tag zu früh. Das ist behoben.", "veroeffentlichen"),
	("Neu", "Vorlagen für Maßnahmen", "Häufig genutzte Maßnahmen lassen sich als Vorlage speichern und mit einem Klick neu anlegen.", None),
]


def neuigkeiten() -> str:
	from tc_backoffice import neuigkeiten as nk

	neu = 0
	for art, titel, text, aktion in NEUIGKEITEN:
		if frappe.db.exists("TC Neuigkeit", {"titel": titel}):
			continue
		doc = frappe.get_doc({"doctype": "TC Neuigkeit", "art": art, "titel": titel, "text": text}).insert(ignore_permissions=True)
		if aktion:
			nk.neuigkeit_aktion(doc.name, aktion)
		neu += 1
	hinweis = "Bitte speichern Sie vorher Ihre Arbeit."
	geplant = frappe.db.exists("TC Aktualisierung", {"hinweis": hinweis, "zustand": "Angekündigt"})
	if not geplant:
		tag = add_days(_heute(), 10)
		while getdate(tag).weekday() >= 5:
			tag = add_days(tag, 1)
		doc = frappe.get_doc(
			{"doctype": "TC Aktualisierung", "beginn": f"{tag} 20:00:00", "ende": f"{tag} 22:00:00", "hinweis": hinweis}
		).insert(ignore_permissions=True)
		nk.ankuendigen(doc.name)
	entwurf = "Neue Funktionen zum Jahresbeginn."
	if not frappe.db.exists("TC Aktualisierung", {"hinweis": entwurf}):
		tag = add_days(_heute(), 30)
		frappe.get_doc(
			{"doctype": "TC Aktualisierung", "beginn": f"{tag} 19:00:00", "ende": f"{tag} 23:00:00", "hinweis": entwurf}
		).insert(ignore_permissions=True)
	gesamt = frappe.db.count("TC Neuigkeit", {"titel": ["in", [n[1] for n in NEUIGKEITEN]]})
	return f"{gesamt} Einträge „Was ist neu“ ({neu} neu, 3 veröffentlicht, 1 Entwurf); 1 Aktualisierung angekündigt, 1 Entwurf"


# ---------------------------------------------------------------- Lernen

KURS = "Träger Complete für neue Kolleginnen und Kollegen"
KAPITEL = [
	(
		"Unser Produkt",
		[
			("Was Träger Complete für Bildungsträger tut", "Träger Complete verwaltet Kurse, Teilnehmende, Anwesenheit und Abrechnung für Bildungsträger nach AZAV."),
			("Pakete und Preise", "Es gibt die Pakete Basic, Premium und Ultra. Abgerechnet wird je Unterrichtseinheit, im Jahresvertrag mit Nachlass."),
		],
	),
	(
		"Unser Backoffice",
		[
			("Vom Lead zum Kunden", "Leads kommen über das Webformular, Messen und Empfehlungen. Aus einem qualifizierten Lead wird ein Deal mit Termin, Demo und Vertrag."),
			("Rechnungen und Mahnungen", "Rechnungen entstehen am zweiten Werktag des Monats. Wer nicht zahlt, bekommt eine Erinnerung und danach zwei Mahnungen."),
			("Support im Helpdesk", "Anfragen der Träger kommen als Ticket. Fehler bitte mit Mandant, Schritten und erwartetem Ergebnis aufnehmen, nie mit Daten von Teilnehmenden."),
		],
	),
]


def kurs() -> str:
	if not frappe.db.exists("DocType", "LMS Course"):
		return "App Lernen fehlt"
	name = frappe.db.get_value("LMS Course", {"title": KURS}, "name")
	if name:
		return f"Kurs „{KURS}“ (schon vorhanden)"
	leitung = _konto("Paul", "Wendelin") or "Administrator"
	kurs = frappe.get_doc(
		{
			"doctype": "LMS Course",
			"title": KURS,
			"short_introduction": "Einführung in Produkt, Vertrieb, Abrechnung und Support in fünf kurzen Lektionen.",
			"description": "<p>Dieser Kurs hilft neuen Kolleginnen und Kollegen beim Start. Er dauert etwa 30 Minuten.</p>",
			"published": 1,
			"published_on": _heute(),
			"instructors": [{"instructor": leitung}],
		}
	).insert(ignore_permissions=True)
	lektionen, kapitel_namen = 0, []
	for titel, inhalte in KAPITEL:
		kapitel = frappe.get_doc({"doctype": "Course Chapter", "course": kurs.name, "title": titel}).insert(ignore_permissions=True)
		kapitel_namen.append(kapitel.name)
		for l_titel, text in inhalte:
			lektion = frappe.get_doc(
				{"doctype": "Course Lesson", "course": kurs.name, "chapter": kapitel.name, "title": l_titel, "body": text, "include_in_preview": 1}
			).insert(ignore_permissions=True)
			kapitel.append("lessons", {"lesson": lektion.name})
			lektionen += 1
		kapitel.save(ignore_permissions=True)
	kurs = frappe.get_doc("LMS Course", kurs.name)
	if not kurs.chapters:
		for name in kapitel_namen:
			kurs.append("chapters", {"chapter": name})
		kurs.save(ignore_permissions=True)
	return f"Kurs „{KURS}“ mit {len(KAPITEL)} Kapiteln und {lektionen} Lektionen"


# ---------------------------------------------------------------- Ablauf der Schritte

SCHRITTE = [
	("Mitarbeitende", mitarbeitende),
	("Leads", leads),
	("Deals und Kunden", deals),
	("Abos", abos),
	("Rechnungen", rechnungen),
	("Zahlungen", zahlungen),
	("Gutschriften", gutschriften),
	("Mahnungen", mahnungen),
	("Bank", bank),
	("Arbeitszeit", arbeitszeit),
	("Helpdesk", tickets),
	("Was ist neu", neuigkeiten),
	("Lernen", kurs),
]
