from decimal import Decimal

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from tc_backoffice import vertrieb
from tc_backoffice.einrichtung import einrichten
from tc_backoffice.einrichtung import vertrieb as ev
from tc_backoffice.einrichtung.test_rechte import person


def lead(**werte):
	doc = {
		"doctype": "CRM Lead",
		"organization": "Testträger Nord",
		"first_name": "Erika",
		"last_name": "Beispiel",
		"email": "erika@traeger-nord.invalid",
		"tc_ansprechpartner_funktion": "Geschäftsführung",
		"source": "Empfehlung",
		"tc_standorte": 3,
		"tc_einwilligung_email": "Ja",
		"status": "Neu",
	}
	doc.update(werte)
	return frappe.get_doc(doc).insert(ignore_permissions=True)


def deal(**werte):
	doc = {"doctype": "CRM Deal", "organization_name": "Testträger Nord", "email": "deal@traeger-nord.invalid", "status": "Termin"}
	doc.update(
		{
			"tc_termin": f"{add_days(nowdate(), 3)} 10:00:00",
			"tc_termin_art": "Teams",
			"tc_erwartung": "Weniger Papier",
			"next_step": "Demo",
			"tc_naechster_schritt_datum": add_days(nowdate(), 3),
		}
	)
	doc.update(werte)
	return frappe.get_doc(doc).insert(ignore_permissions=True)


def vertrag_felder():
	return {
		"tc_paket": "basic",
		"tc_laufzeit": "Jahr",
		"tc_rechnungsempfaenger": "Zentral",
		"tc_unterzeichner_name": "Erika Beispiel",
		"tc_unterzeichner_funktion": "Geschäftsführerin",
		"tc_unterzeichner_email": "erika@traeger-sued.invalid",
		"tc_vertretung_geprueft": 1,
		"tc_startdatum": add_days(nowdate(), 14),
		"tc_zahlungsweg": "Überweisung",
		"tc_kurzname": "sued",
		"tc_strasse": "Musterstraße 1",
		"tc_plz": "10115",
		"tc_ort": "Berlin",
	}


class TestVertrieb(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		einrichten()

	def test_lead_ohne_pflichtfelder_nicht_qualifiziert(self):
		doc = lead(email="a@traeger-nord.invalid")
		doc.status = "Qualifiziert"
		self.assertRaises(frappe.ValidationError, doc.save)
		doc.reload()
		doc.update({"status": "Qualifiziert", "tc_teilnehmer_ca": 120, "tc_azav_pilot": "Ja", "tc_entscheider": "GF", "tc_zeitrahmen": "Q1"})
		doc.save()
		self.assertEqual(doc.status, "Qualifiziert")

	def test_dublette_per_email_wird_abgewiesen(self):
		lead(email="dublette@traeger-nord.invalid")
		self.assertRaises(frappe.DuplicateEntryError, lead, email="dublette@traeger-nord.invalid", organization="Anderer Träger")

	def test_zuweisung_reihum(self):
		person("sdr-a", "TC SDR")
		person("sdr-b", "TC SDR")
		besitzer = [lead(email=f"reihum{i}@traeger.invalid", organization=f"Reihum {i}").reload().lead_owner for i in range(2)]
		self.assertTrue(all(besitzer))
		self.assertNotEqual(besitzer[0], besitzer[1])

	def test_deal_ohne_pflichtfelder_nicht_weiter(self):
		doc = deal()
		doc.status = "Demo"
		self.assertRaises(frappe.ValidationError, doc.save)
		doc.reload()
		doc.update({"status": "Demo", "tc_einwaende": "Preis", "tc_wettbewerber": "keiner", "tc_entscheidungsweg": "GF allein"})
		doc.save()
		self.assertEqual(doc.status, "Demo")

	def test_kein_deal_ohne_naechsten_schritt(self):
		doc = deal()
		doc.tc_naechster_schritt_datum = None
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_vertrag_braucht_vertretungsbefugnis(self):
		doc = deal(tc_einwaende="x", tc_wettbewerber="y", tc_entscheidungsweg="z")
		doc.update(vertrag_felder())
		doc.tc_vertretung_geprueft = 0
		doc.status = "Vertrag"
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_vertrag_braucht_die_anschrift_des_traegers(self):
		"""Entscheidung 5.12.2026: ohne Straße, PLZ und Ort kein Vertrag und kein „Gewonnen“ (sonst scheitert die E-Rechnung)."""
		doc = deal(tc_einwaende="x", tc_wettbewerber="y", tc_entscheidungsweg="z")
		ohne = {**vertrag_felder(), "tc_strasse": None, "tc_plz": None, "tc_ort": None}
		for stufe in ("Vertrag", "Gewonnen"):
			with self.assertRaises(frappe.ValidationError) as fehler:
				doc.reload()
				doc.update({**ohne, "status": stufe})
				doc.save()
			self.assertIn("Straße und Hausnummer", str(fehler.exception))
			self.assertIn("PLZ", str(fehler.exception))
			self.assertIn("Ort", str(fehler.exception))
		doc.reload()
		doc.update({**vertrag_felder(), "status": "Vertrag"})
		doc.save()
		self.assertEqual(doc.status, "Vertrag")

	def abgelehnt(self, doc, **werte):
		"""Speichern scheitert an der fachlichen Prüfung. Ein gescheiterter Versuch verstellt den Zeitstempel im Speicher,
		deshalb vorher und nachher neu laden: Sonst scheitert jeder weitere Versuch schon am Zeitstempel."""
		doc.reload()
		doc.update(werte)
		with self.assertRaises(frappe.ValidationError) as fehler:
			doc.save()
		self.assertNotIsInstance(fehler.exception, frappe.TimestampMismatchError)
		doc.reload()

	def test_kurzname_in_der_form_des_produkts(self):
		"""Das Produkt nimmt als Kurzname nur 3 bis 40 Zeichen aus Kleinbuchstaben, Ziffern und Bindestrich."""
		doc = deal()
		for falsch in ("ab", "-abc", "träger", "a_b_c", "zwei worte", "a" * 41):
			self.abgelehnt(doc, tc_kurzname=falsch)
		doc.tc_kurzname = "  Traeger-Sued-2 "
		doc.save()
		self.assertEqual(doc.tc_kurzname, "traeger-sued-2")

	def test_anschrift_und_rechtliches_wie_in_der_plattform(self):
		"""Felder wie im Fenster „Träger anlegen“ der Plattform; optional, aber nur vollständig und in gültiger Form."""
		doc = deal()
		self.abgelehnt(doc, tc_strasse="Musterstraße 1")  # Straße, PLZ und Ort gehören zusammen
		self.abgelehnt(doc, tc_strasse="Musterstraße 1", tc_plz="1011", tc_ort="Berlin")  # PLZ fünfstellig
		doc.update({"tc_strasse": "Musterstraße 1", "tc_plz": "10115", "tc_ort": "Berlin"})
		doc.save()
		for feld, falsch in (
			("tc_strasse", "Musterstraße"),
			("tc_traeger_email", "keine-adresse"),
			("tc_telefon", "bitte anrufen"),
			("tc_registergericht", "Berlin"),
			("tc_ort", "x" * 201),
		):
			self.abgelehnt(doc, **{feld: falsch})
		doc.update({"tc_traeger_email": "info@traeger-nord.invalid", "tc_telefon": "030 1234567", "tc_rechtsform": "gGmbH", "tc_registergericht": "Amtsgericht Berlin"})
		doc.save()
		self.abgelehnt(deal(), tc_rechtsform="GmbH")  # Rechtliches nur zusammen mit der Anschrift
		self.assertEqual([o for o in frappe.get_meta("CRM Deal").get_field("tc_rechtsform").options.split("\n") if o], ["GmbH", "gGmbH", "e. V.", "UG (haftungsbeschränkt)", "GmbH & Co. KG", "Einzelunternehmen", "Andere"])

	def test_preisrechner_cent_genau(self):
		monat = vertrieb.preisrechner("premium", "Monat", 37, 12.35)
		# 37 × 12,35 × 0,30 = 137,0850 → 137,09
		self.assertEqual(Decimal(str(monat["tc_monatswert"])), Decimal("137.09"))
		jahr = vertrieb.preisrechner("premium", "Jahr", 37, 12.35)
		# mit 20 % Nachlass: 109,668 → 109,67
		self.assertEqual(Decimal(str(jahr["tc_monatswert"])), Decimal("109.67"))
		self.assertEqual(Decimal(str(jahr["tc_monatswert_niedrig"])), Decimal("82.25"))
		self.assertEqual(Decimal(str(jahr["tc_monatswert_hoch"])), Decimal("137.09"))

	def test_durchlauf_lead_bis_gewonnen(self):
		"""Erfundener Träger von Lead bis Vertrag, dann Gewonnen mit Onboarding-Projekt."""
		l = lead(organization="Testträger Süd", email="kontakt@traeger-sued.invalid")
		l.update({"status": "Qualifiziert", "tc_teilnehmer_ca": 80, "tc_azav_pilot": "Nein", "tc_entscheider": "GF", "tc_zeitrahmen": "sofort"})
		l.save()
		d = deal(organization_name="Testträger Süd", lead=l.name, email="kontakt@traeger-sued.invalid")
		self.assertTrue(frappe.db.exists("CRM Task", {"reference_docname": d.name, "title": "Vorbereitung"}))
		d.update({"status": "Demo", "tc_einwaende": "Umstieg", "tc_wettbewerber": "keiner", "tc_entscheidungsweg": "GF"})
		d.save()
		# Vorgabe 5.12.2026: nach der Demo folgt der Vertrag, eine Stufe „Angebot“ gibt es nicht mehr
		d.update({"status": "Vertrag", **vertrag_felder(), "tc_teilnehmer": 80, "tc_ue_je_teilnehmer": 10})
		d.save()
		self.assertEqual(Decimal(str(d.tc_monatswert)), Decimal("128.00"))
		self.assertEqual(d.tc_einrichtung_email, d.tc_unterzeichner_email)
		d.status = "Gewonnen"
		d.save()
		self.assertTrue(frappe.db.exists("Project", {"project_name": "Onboarding " + (d.organization or d.name)}))

	def test_verloren_mit_grund_und_wiedervorlage(self):
		doc = deal()
		doc.status = "Verloren"
		self.assertRaises(frappe.ValidationError, doc.save)
		doc.reload()
		doc.update({"status": "Verloren", "lost_reason": "Preis", "tc_wiedervorlage": add_days(nowdate(), 90)})
		doc.save()
		self.assertTrue(frappe.db.exists("CRM Task", {"reference_docname": doc.name, "title": "Wiedervorlage"}))

	def test_nur_die_eigenen_stufen(self):
		"""Vorgabe 5.12.2026: Pipeline deutsch und kurz. Die englischen Stufen von Frappe CRM sind weg."""
		self.assertEqual(frappe.get_all("CRM Lead Status", order_by="position", pluck="name"), ["Neu", "Nicht erreicht", "Qualifiziert", "Aussortiert"])
		self.assertEqual(frappe.get_all("CRM Deal Status", order_by="position", pluck="name"), ["Termin", "Demo", "Vertrag", "Gewonnen", "Verloren"])
		self.assertEqual(set(vertrieb.DEAL_PFLICHT), {"Termin", "Demo", "Vertrag", "Gewonnen", "Verloren"})
		for doctype, eigene in (("CRM Lost Reason", ev.VERLUSTGRUENDE), ("CRM Lead Source", ev.QUELLEN)):
			fremd = set(frappe.get_all(doctype, pluck="name")) - set(eigene)
			benutzt = {x for x in fremd if frappe.db.exists("CRM Lead", {"source": x}) or frappe.db.exists("CRM Deal", {"lost_reason": x})}
			self.assertEqual(fremd - benutzt, set(), doctype)

	def test_lead_ohne_stufe_beginnt_in_neu_mit_pflichtfeldern(self):
		"""Ohne Angabe wählt das CRM die erste offene Stufe. Das ist „Neu“, und deren Pflichtfelder greifen."""
		werte = {
			"doctype": "CRM Lead",
			"organization": "Testträger Stufe",
			"first_name": "Erika",
			"email": "stufe@traeger-stufe.invalid",
			"tc_ansprechpartner_funktion": "Leitung",
			"source": "Telefon",
			"tc_standorte": 1,
		}
		self.assertRaises(frappe.ValidationError, frappe.get_doc(werte).insert, ignore_permissions=True)  # Einwilligung fehlt
		doc = frappe.get_doc({**werte, "tc_einwilligung_email": "Nein"}).insert(ignore_permissions=True)
		self.assertEqual(doc.status, "Neu")

	def test_fremde_stufe_wird_abgewiesen(self):
		"""Weder die alten englischen Stufen noch eine im CRM neu angelegte umgehen Pflichtfelder und „Gewonnen“."""
		for name, typ in (("Won", "Won"), ("Zwischenstufe", "Ongoing")):
			if not frappe.db.exists("CRM Deal Status", name):
				frappe.get_doc({"doctype": "CRM Deal Status", "deal_status": name, "type": typ, "position": 99}).insert(ignore_permissions=True)
			doc = deal(email=f"fremd-{typ.lower()}@traeger-nord.invalid")
			doc.status = name
			self.assertRaises(frappe.ValidationError, doc.save)
			self.assertFalse(frappe.db.exists("Customer", {"tc_crm_deal": doc.name}))
		self.assertRaises(frappe.ValidationError, lead, email="fremd@traeger-nord.invalid", status="New")
		ev.einrichten()
		self.assertFalse(frappe.db.exists("CRM Deal Status", "Won"))
		self.assertFalse(frappe.db.exists("CRM Deal Status", "Zwischenstufe"))

	def test_bestand_zieht_aus_entfernten_stufen_um(self):
		"""Einträge in einer entfernten Stufe verschwinden nicht. „Won“ wird „Vertrag“: Kunde, Abo und Mandant entstehen
		erst beim geprüften Wechsel auf „Gewonnen“."""
		for name in ("Won", "Angebot"):
			if not frappe.db.exists("CRM Deal Status", name):
				frappe.get_doc({"doctype": "CRM Deal Status", "deal_status": name, "type": "Ongoing", "position": 98}).insert(ignore_permissions=True)
		alt, angebot = deal(email="alt-won@traeger-nord.invalid"), deal(email="alt-angebot@traeger-nord.invalid")
		frappe.db.set_value("CRM Deal", alt.name, "status", "Won")
		frappe.db.set_value("CRM Deal", angebot.name, "status", "Angebot")
		ev.einrichten()
		self.assertEqual(frappe.db.get_value("CRM Deal", alt.name, "status"), "Vertrag")
		self.assertEqual(frappe.db.get_value("CRM Deal", angebot.name, "status"), "Demo")
		self.assertFalse(frappe.db.exists("Customer", {"tc_crm_deal": alt.name}))
		self.assertTrue(frappe.db.exists("Comment", {"reference_doctype": "CRM Deal", "reference_name": alt.name, "content": ["like", "%Won%"]}))

	def test_webformular_haken_wird_ja(self):
		"""Der Haken des Webformulars steht am Lead als „Ja“; Funktion und Standorte sind dort Pflicht."""
		doc = lead(email="web@traeger-web.invalid", organization="Testträger Web", tc_einwilligung_email=1)
		self.assertEqual(doc.tc_einwilligung_email, "Ja")
		pflicht = {f.fieldname for f in frappe.get_doc("Web Form", "anfrage").web_form_fields if f.reqd}
		self.assertGreaterEqual(pflicht, {"organization", "first_name", "tc_ansprechpartner_funktion", "tc_standorte", "tc_einwilligung_email"})

	def test_pflichtfelder_stehen_in_den_masken_des_crm(self):
		"""Die CRM-Oberfläche zeigt nur Felder aus ihren Layouts. Jedes Pflichtfeld einer Stufe muss dort stehen."""
		from crm.fcrm.doctype.crm_fields_layout.crm_fields_layout import get_fields_layout

		def felder(doctype, art):
			layout = frappe.parse_json(frappe.db.get_value("CRM Fields Layout", {"dt": doctype, "type": art}, "layout") or "[]")
			abschnitte = layout[0]["sections"] if layout and "sections" in layout[0] else layout
			return {f for a in abschnitte for s in a.get("columns") or [] for f in s.get("fields") or []}

		lead_seite = felder("CRM Lead", "Side Panel") | felder("CRM Lead", "Quick Entry")
		for stufe, pflicht in vertrieb.LEAD_PFLICHT.items():
			self.assertEqual(set(pflicht) - lead_seite, set(), f"Lead, {stufe}")
		self.assertEqual(set(vertrieb.LEAD_PFLICHT["Neu"]) - felder("CRM Lead", "Quick Entry"), set(), "Lead anlegen")
		deal_seite = felder("CRM Deal", "Side Panel") | {"lost_reason"}  # den Verlustgrund fragt das CRM selbst ab
		for stufe, pflicht in vertrieb.DEAL_PFLICHT.items():
			self.assertEqual(set(pflicht) - deal_seite, set(), f"Deal, {stufe}")
		# „In Deal umwandeln“ fragt die Felder der ersten Stufe ab
		umwandeln = {f["fieldname"] for t in get_fields_layout("CRM Deal", "Required Fields") for a in t["sections"] for s in a["columns"] for f in s["fields"]}
		self.assertEqual(set(vertrieb.DEAL_PFLICHT["Termin"]) - umwandeln, set())

	def test_pipeline_zeigt_jede_stufe_in_ihrer_farbe(self):
		"""Rückmeldung 6.12.2026: „Gewonnen“ war rot, „Vertrag“ grün. Ohne gespeicherte Ansicht färbt das CRM die Spalten
		der Reihe nach. Deshalb gibt es je Belegart eine Ansicht für alle, mit den eigenen Stufen und ihren Farben."""
		from crm.api.views import get_views

		farben = {"CRM Lead": {"Neu": "gray", "Nicht erreicht": "orange", "Qualifiziert": "green", "Aussortiert": "red"}}
		farben["CRM Deal"] = {"Termin": "gray", "Demo": "blue", "Vertrag": "orange", "Gewonnen": "green", "Verloren": "red"}
		for doctype, soll in farben.items():
			stufen = frappe.get_all(f"{doctype} Status", fields=["name", "color"], order_by="position")
			self.assertEqual({s.name: s.color for s in stufen}, soll, doctype)
			fuer_alle = frappe.get_all("CRM View Settings", filters={"dt": doctype, "type": "kanban", "is_standard": 1, "user": ""}, fields=["name", "kanban_columns", "column_field"])
			self.assertEqual(len(fuer_alle), 1, doctype)
			self.assertEqual(fuer_alle[0].column_field, "status")
			spalten = frappe.parse_json(fuer_alle[0].kanban_columns)
			self.assertEqual([(s["name"], s["color"]) for s in spalten], list(soll.items()), doctype)
		# Jede Person im Vertrieb bekommt diese Ansicht, auch ohne eigene Einstellung
		frappe.set_user(person("ae", "TC Vertrieb (AE)"))
		try:
			sicht = [v for v in get_views("CRM Deal") if v.get("type") == "kanban" and v.get("is_standard")]
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(len(sicht), 1)
		self.assertEqual({s["name"]: s["color"] for s in frappe.parse_json(sicht[0]["kanban_columns"])}, farben["CRM Deal"])
		# Zweiter Lauf legt nichts doppelt an
		ev.einrichten()
		self.assertEqual(frappe.db.count("CRM View Settings", {"dt": "CRM Deal", "type": "kanban", "is_standard": 1, "user": ""}), 1)

	def test_eigene_ansicht_behaelt_stufen_und_farben(self):
		"""Speichert jemand im CRM eine eigene Kanban-Ansicht, bleiben Reihenfolge, Stufen und Farben die der Pipeline.
		Eigene Angaben je Spalte (hier: eingeklappt) bleiben erhalten; Ansichten nach einem anderen Feld bleiben unberührt."""
		nutzer = person("ae", "TC Vertrieb (AE)")
		alt = [{"name": "Gewonnen", "color": "red", "collapsed": True}, {"name": "Won", "color": "green"}, {"name": "Termin"}]
		werte = {"doctype": "CRM View Settings", "label": "Meine Pipeline", "type": "kanban", "dt": "CRM Deal", "route_name": "Deals", "user": nutzer}
		eigene = frappe.get_doc({**werte, "column_field": "status", "kanban_columns": frappe.as_json(alt)}).insert(ignore_permissions=True)
		spalten = frappe.parse_json(eigene.kanban_columns)
		self.assertEqual([(s["name"], s["color"]) for s in spalten], [(n, f) for n, _a, f, _w in ev.DEAL_STUFEN])
		self.assertTrue(next(s for s in spalten if s["name"] == "Gewonnen").get("collapsed"))
		andere = frappe.get_doc({**werte, "label": "Nach Paket", "column_field": "tc_paket", "kanban_columns": frappe.as_json(alt)}).insert(ignore_permissions=True)
		self.assertEqual(frappe.parse_json(andere.kanban_columns), alt)
		eigene.delete(ignore_permissions=True)
		andere.delete(ignore_permissions=True)

	def test_texte_des_crm_auf_deutsch(self):
		"""Frappe CRM liefert „Warscheinlichkeit“ und lässt „Primary email“ englisch. Eigene Übersetzungen gehen vor."""
		from frappe.translate import get_all_translations

		texte = get_all_translations("de")
		self.assertEqual(texte.get("Probability"), "Wahrscheinlichkeit")
		self.assertEqual(texte.get("Primary email"), "E-Mail")
		for quelle, ziel in ev.UEBERSETZUNGEN.items():
			self.assertEqual(texte.get(quelle), ziel, quelle)

	def test_helpdesk_kunde_und_kontakt(self):
		kunde = frappe.get_doc({"doctype": "Customer", "customer_name": "Testträger Helpdesk", "customer_type": "Company"}).insert(ignore_permissions=True)
		hd = frappe.db.get_value("HD Customer", {"erpnext_customer": kunde.name}, "name")
		self.assertEqual(hd, "Testträger Helpdesk")
		kontakt = frappe.get_doc(
			{"doctype": "Contact", "first_name": "Max", "email_ids": [{"email_id": "max@traeger-hd.invalid", "is_primary": 1}], "links": [{"link_doctype": "Customer", "link_name": kunde.name}]}
		).insert(ignore_permissions=True)
		self.assertIn(("HD Customer", hd), {(l.link_doctype, l.link_name) for l in kontakt.links})
		for art in ("Frage", "Fehler", "Rechnung", "Wunsch", "Kündigung"):
			self.assertTrue(frappe.db.exists("HD Ticket Type", art))

	def test_projektvorlagen(self):
		self.assertTrue(frappe.db.exists("Project Template", "Onboarding Start leer"))
		self.assertTrue(frappe.db.exists("Project Template", "Onboarding Datenübernahme"))
		self.assertTrue(frappe.db.exists("Web Form", {"route": "anfrage", "doc_type": "CRM Lead"}))
