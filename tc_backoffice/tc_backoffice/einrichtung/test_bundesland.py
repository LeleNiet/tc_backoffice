import frappe
from frappe.tests import IntegrationTestCase

from tc_backoffice import bundesland
from tc_backoffice.einrichtung.test_vertrieb import deal


def anschrift(plz, ort, **werte):
	doc = {"doctype": "Address", "address_title": "Testträger Bundesland", "address_type": "Billing", "address_line1": "Musterstraße 1"}
	return frappe.get_doc({**doc, "pincode": plz, "city": ort, "country": "Germany", **werte}).insert(ignore_permissions=True)


class TestBundesland(IntegrationTestCase):
	"""Entscheidung 6.12.2026: Das Bundesland ist kein Feld der Anschrift am Deal. Es wird aus der PLZ gesetzt."""

	def test_zuordnung_vollstaendig(self):
		namen, eindeutig, mehrdeutig = bundesland._zuordnung()
		self.assertEqual(len(namen), 16)
		self.assertGreater(len(eindeutig), 8000)
		self.assertEqual(set(eindeutig.values()), set(namen))
		self.assertEqual(set(eindeutig) & set(mehrdeutig), set())
		for plz in [*eindeutig, *mehrdeutig]:
			self.assertRegex(plz, r"^\d{5}$")
		# dieselben Namen wie die Auswahl „Bundesland des Sitzes“ in den Einstellungen
		sitz = [o for o in frappe.get_meta("TC Einstellungen").get_field("bundesland_sitz").options.split("\n") if o]
		self.assertEqual(bundesland.laender(), sorted(sitz))

	def test_bundesland_zur_plz(self):
		beispiele = {
			"01067": "Sachsen",
			"10115": "Berlin",
			"14467": "Brandenburg",
			"18055": "Mecklenburg-Vorpommern",
			"20095": "Hamburg",
			"24103": "Schleswig-Holstein",
			"28195": "Bremen",
			"27568": "Bremen",
			"30159": "Niedersachsen",
			"39104": "Sachsen-Anhalt",
			"50667": "Nordrhein-Westfalen",
			"55116": "Rheinland-Pfalz",
			"60311": "Hessen",
			"66111": "Saarland",
			"70173": "Baden-Württemberg",
			"80331": "Bayern",
			"99084": "Thüringen",
		}
		for plz, land in beispiele.items():
			self.assertEqual(bundesland.zur_plz(plz), land, plz)
		self.assertEqual(bundesland.zur_plz(" 80331 "), "Bayern")
		for unbekannt in ("00000", "87491", "1011", "", None):  # 87491 Jungholz liegt in Österreich
			self.assertEqual(bundesland.zur_plz(unbekannt), "", unbekannt)

	def test_plz_ueber_die_landesgrenze(self):
		"""Der Ort entscheidet, sonst das Land mit den meisten Orten; bei Gleichstand bleibt es offen."""
		self.assertEqual(bundesland.zur_plz("21039", "Hamburg"), "Hamburg")
		self.assertEqual(bundesland.zur_plz("21039", "Hamburg Bergedorf"), "Hamburg")
		self.assertEqual(bundesland.zur_plz("21039", "  börnsen "), "Schleswig-Holstein")
		self.assertEqual(bundesland.zur_plz("22113", "Oststeinbek"), "Schleswig-Holstein")
		self.assertEqual(bundesland.zur_plz("22113"), "Hamburg")
		self.assertEqual(bundesland.zur_plz("12529", "Schönefeld"), "Brandenburg")
		self.assertEqual(bundesland.zur_plz("12529", "Berlin"), "Berlin")
		self.assertEqual(bundesland.zur_plz("12529", "Anderswo"), "")
		self.assertEqual(bundesland.zur_plz("12529", "Anderswo", bisher="Brandenburg"), "Brandenburg")
		self.assertEqual(bundesland.zur_plz("12529", "Anderswo", bisher="Bayern"), "")

	def test_deal_bekommt_das_bundesland_ohne_eingabe(self):
		doc = deal(email="land@traeger-land.invalid", tc_strasse="Musterstraße 1", tc_plz="50667", tc_ort="Köln")
		self.assertEqual(doc.tc_bundesland, "Nordrhein-Westfalen")
		doc.update({"tc_plz": "80331", "tc_ort": "München", "tc_bundesland": "Berlin"})  # von Hand zählt nicht
		doc.save()
		self.assertEqual(doc.tc_bundesland, "Bayern")
		doc.update({"tc_strasse": None, "tc_plz": None, "tc_ort": None})
		doc.save()
		self.assertFalse(doc.tc_bundesland)
		feld = frappe.get_meta("CRM Deal").get_field("tc_bundesland")
		self.assertTrue(feld.read_only)

	def test_bundesland_steht_in_keiner_maske_des_crm(self):
		"""Kein Feld in der Anschrift: Die Masken des CRM bleiben bei Straße, PLZ, Ort, E-Mail-Adresse und Telefon."""
		for name in frappe.get_all("CRM Fields Layout", filters={"dt": "CRM Deal"}, pluck="name"):
			self.assertNotIn("tc_bundesland", frappe.db.get_value("CRM Fields Layout", name, "layout") or "", name)
		abschnitt = [f.fieldname for f in frappe.get_meta("CRM Deal").fields]
		anfang, ende = abschnitt.index("tc_anschrift_abschnitt"), abschnitt.index("tc_rechtliches_abschnitt")
		self.assertNotIn("tc_bundesland", abschnitt[anfang:ende])

	def test_anschrift_bekommt_das_bundesland(self):
		doc = anschrift("66111", "Saarbrücken")
		self.assertEqual(doc.state, "Saarland")
		doc.update({"pincode": "99084", "city": "Erfurt"})
		doc.save()
		self.assertEqual(doc.state, "Thüringen")
		# über die Landesgrenze bleibt die Angabe von Hand stehen
		grenze = anschrift("12529", "Anderswo", state="Brandenburg")
		self.assertEqual(grenze.state, "Brandenburg")
		# Ausland und unbekannte Postleitzahl bleiben unberührt
		ausland = anschrift("1010", "Wien", country="Austria", state="Wien")
		self.assertEqual(ausland.state, "Wien")
		self.assertFalse(anschrift("00000", "Nirgends").state)

	def test_bestand_wird_nachgezogen(self):
		alt = anschrift("30159", "Hannover")
		frappe.db.set_value("Address", alt.name, "state", None)
		doc = deal(email="bestand@traeger-land.invalid", tc_strasse="Musterstraße 1", tc_plz="70173", tc_ort="Stuttgart")
		frappe.db.set_value("CRM Deal", doc.name, "tc_bundesland", None)
		bundesland.nachziehen()
		self.assertEqual(frappe.db.get_value("Address", alt.name, "state"), "Niedersachsen")
		self.assertEqual(frappe.db.get_value("CRM Deal", doc.name, "tc_bundesland"), "Baden-Württemberg")
