"""Tests des Produkt-Simulators. Aufruf: python3 -m unittest discover -s simulatoren/produkt"""

import datetime as dt
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

os.environ.setdefault("SIM_LEISE", "1")
os.environ["SIM_MANDANTEN"] = "3"
import produkt_sim as sim  # noqa: E402


class SimTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.server = ThreadingHTTPServer(("127.0.0.1", 0), sim.Handler)
		cls.basis = f"http://127.0.0.1:{cls.server.server_address[1]}"
		threading.Thread(target=cls.server.serve_forever, daemon=True).start()

	@classmethod
	def tearDownClass(cls):
		cls.server.shutdown()

	def setUp(self):
		self.ruf("POST", "/sim/zuruecksetzen", {})

	def ruf(self, methode, pfad, daten=None, schluessel=sim.SCHLUESSEL):
		url = self.basis + (pfad if pfad.startswith("/sim/") else sim.PREFIX + pfad)
		body = None if daten is None else json.dumps(daten).encode()
		req = urllib.request.Request(url, data=body, method=methode, headers={"Authorization": f"Bearer {schluessel}", "Content-Type": "application/json"})
		try:
			with urllib.request.urlopen(req) as r:
				inhalt = r.read()
				return r.status, json.loads(inhalt) if inhalt else None
		except urllib.error.HTTPError as e:
			return e.code, json.loads(e.read() or b"null")

	def neu(self, kn="K-1", **extra):
		daten = {"kundennummer": kn, "kurzname": kn.lower(), "name": "Träger A", "paket": "premium", "weg": "manuell",
			"einrichtung": {"name": "Erika Beispiel", "email": "gf@example.invalid"}} | extra
		return self.ruf("POST", "/mandanten", daten)

	def test_zuruecksetzen_mit_anzahl(self):
		self.ruf("POST", "/sim/zuruecksetzen", {"anzahl": 25})
		_, zustand = self.ruf("POST", "/sim/zustand", {})
		self.assertEqual(zustand["mandanten"], 25)

	def test_zuruecksetzen_mit_kundennummern_ab(self):
		self.ruf("POST", "/sim/zuruecksetzen", {"anzahl": 2, "nummer_ab": 20000})
		status, m = self.ruf("GET", "/mandanten/20001")
		self.assertEqual(status, 200)
		self.assertEqual(m["kundennummer"], "20001")

	def test_ohne_schluessel_verweigert(self):
		self.assertEqual(self.ruf("GET", "/aenderungen", schluessel="falsch")[0], 401)

	def test_anlegen_ist_wiederholbar(self):
		code, m = self.neu()
		self.assertEqual(code, 201)
		code2, m2 = self.neu()
		self.assertEqual(code2, 200)
		self.assertEqual(m["mandant_id"], m2["mandant_id"])
		self.assertEqual(self.neu(paket="ultra")[0], 409)

	def test_downgrade_fristen_wie_im_plan(self):
		for eingang, ab in (("2027-03-10", "2027-04-16"), ("2027-03-15", "2027-04-16"), ("2027-03-20", "2027-05-01")):
			self.assertEqual(sim.downgrade_ab(dt.date.fromisoformat(eingang)).isoformat(), ab)

	def test_downgrade_im_jahresvertrag_vorgemerkt(self):
		self.neu(laufzeit_ende="2027-12-31")
		self.ruf("PUT", "/mandanten/K-1/laufzeit", {"laufzeit_ende": "2027-12-31"})
		code, w = self.ruf("POST", "/mandanten/K-1/paketwechsel", {"paket": "basic", "eingang": "2027-03-10"})
		self.assertEqual(code, 200)
		self.assertEqual((w["art"], w["ab"], w["vorgemerkt"]), ("downgrade", "2028-01-01", True))

	def test_upgrade_sofort(self):
		self.neu()
		code, w = self.ruf("POST", "/mandanten/K-1/paketwechsel", {"paket": "ultra", "eingang": dt.date.today().isoformat()})
		self.assertEqual((code, w["art"]), (200, "upgrade"))
		self.assertEqual(self.ruf("GET", "/mandanten/K-1")[1]["paket"]["aktuell"], "ultra")

	def test_vertragsende_hat_vorrang(self):
		self.neu()
		self.ruf("PUT", "/mandanten/K-1/einschraenkung", {"zustand": "nur_lesen", "grund": "zahlungsverzug"})
		code, m = self.ruf("PUT", "/mandanten/K-1/einschraenkung", {"zustand": "nur_lesen", "grund": "vertragsende"})
		self.assertEqual(m["grund"], "vertragsende")
		code, _ = self.ruf("PUT", "/mandanten/K-1/einschraenkung", {"zustand": "aktiv", "grund": "zahlungsverzug"})
		self.assertEqual(code, 409)

	def test_nutzung_zwei_nachkommastellen(self):
		code, n = self.ruf("GET", "/mandanten/SIM-00001/nutzung/2026-11")
		self.assertEqual(code, 200)
		for z in n["zeilen"]:
			self.assertRegex(z["ue"], r"^\d+\.\d{2}$")
		self.assertEqual(self.ruf("GET", "/mandanten/SIM-00001/nutzung/" + dt.date.today().strftime("%Y-%m"))[0], 425)

	def test_vorgegebene_nutzung_auch_fuer_kuenftigen_monat(self):
		zeilen = [{"standort_id": "a", "standort_name": "A", "paket": "basic", "ue": "1.25"}]
		self.ruf("POST", "/sim/nutzung", {"kundennummer": "SIM-00001", "monat": "2099-01", "zeilen": zeilen})
		code, n = self.ruf("GET", "/mandanten/SIM-00001/nutzung/2099-01")
		self.assertEqual((code, n["zeilen"], n["nachtraege"]), (200, zeilen, []))
		self.assertEqual(self.ruf("GET", "/mandanten/SIM-00001/nutzung/2099-02")[0], 425)

	def test_rechnung_ablegen_wiederholbar_und_unveraenderlich(self):
		import base64
		import hashlib

		pdf = b"%PDF-1.4 Beispielrechnung"
		daten = {
			"nummer": "RE-1", "art": "rechnung", "datum": "2027-04-02", "faellig_am": "2027-04-16", "leistungsmonat": "2027-03",
			"betrag": "12.34", "sha256": hashlib.sha256(pdf).hexdigest(), "pdf": base64.b64encode(pdf).decode(),
		}
		self.assertEqual(self.ruf("PUT", "/mandanten/SIM-00001/rechnungen/RE-1", daten)[0], 201)
		self.assertEqual(self.ruf("PUT", "/mandanten/SIM-00001/rechnungen/RE-1", daten)[0], 200)
		code, liste = self.ruf("GET", "/mandanten/SIM-00001/rechnungen")
		self.assertEqual((code, [r["nummer"] for r in liste]), (200, ["RE-1"]))
		self.assertNotIn("pdf", liste[0])
		anders = b"%PDF-1.4 geaendert"
		code, _ = self.ruf("PUT", "/mandanten/SIM-00001/rechnungen/RE-1", {**daten, "sha256": hashlib.sha256(anders).hexdigest(), "pdf": base64.b64encode(anders).decode()})
		self.assertEqual(code, 409)
		self.assertEqual(self.ruf("PUT", "/mandanten/SIM-00001/rechnungen/RE-2", {**daten, "nummer": "RE-2", "sha256": "0" * 64})[0], 422)
		self.assertEqual(self.ruf("PUT", "/mandanten/SIM-00001/rechnungen/RE-3", {**daten, "nummer": "RE-3", "pdf": base64.b64encode(b"kein pdf").decode()})[0], 422)

	def test_stoerung(self):
		self.ruf("POST", "/sim/stoerung", {"anzahl": 1})
		self.assertEqual(self.ruf("GET", "/aenderungen")[0], 503)
		self.assertEqual(self.ruf("GET", "/aenderungen")[0], 200)

	def test_aenderungen_seit(self):
		code, alle = self.ruf("GET", "/aenderungen")
		self.assertEqual(len(alle["mandanten"]), 3)
		bis = alle["bis"]
		code, keine = self.ruf("GET", "/aenderungen?seit=" + (dt.datetime.fromisoformat(bis.replace("Z", "+00:00")) + dt.timedelta(seconds=5)).isoformat().replace("+", "%2B"))
		self.assertEqual(keine["mandanten"], [])


if __name__ == "__main__":
	unittest.main()
