"""Revolut Business: Kontoumsätze und Belege der Kartenzahlungen abholen (nur lesend).

Anmeldung nach Revolut: Refresh-Token plus signierter Nachweis (JWT, RS256) gegen ein Zugriffs-Token,
das eine Weile gilt. Dieses Modul ruft nur lesende Endpunkte auf; Zahlungen löst es nie aus.
Getestet nur gegen eine Attrappe (Revolut-Zugang fehlt noch).
"""

import time

import frappe
import jwt
import requests
from frappe import _
from frappe.utils import add_days, get_datetime, getdate, now_datetime

from tc_backoffice import meldungen
from tc_backoffice.bank_belege import umsaetze
from tc_backoffice.bank_belege.freigabe import automatik
from tc_backoffice.bank_belege.geld import betrag
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen

TOKEN_CACHE = "tc_revolut_zugriff"
ZEITLIMIT = 30
UEBERLAPPUNG_TAGE = 3
SEITE = 1000


class RevolutFehler(Exception):
	pass


class Revolut:
	def __init__(self, e=None, sitzung=None):
		self.e = e or einstellungen()
		self.basis = (self.e.revolut_basis_url or "").rstrip("/")
		if not self.basis.startswith("https://"):
			raise RevolutFehler(_("Die Adresse der Revolut-API muss mit https:// beginnen."))
		self.sitzung = sitzung or requests.Session()

	def _nachweis(self) -> str:
		schluessel = self.e.get_password("revolut_privater_schluessel", raise_exception=False)
		if not (schluessel and self.e.revolut_client_id and self.e.revolut_aussteller):
			raise RevolutFehler(_("Client-ID, Aussteller oder privater Schlüssel für Revolut fehlen."))
		jetzt = int(time.time())
		return jwt.encode(
			{
				"iss": self.e.revolut_aussteller,
				"sub": self.e.revolut_client_id,
				"aud": "https://revolut.com",
				"iat": jetzt,
				"exp": jetzt + 300,
			},
			schluessel,
			algorithm="RS256",
		)

	def zugriff(self) -> str:
		token = frappe.cache.get_value(TOKEN_CACHE)
		if token:
			return token
		refresh = self.e.get_password("revolut_refresh_token", raise_exception=False)
		if not refresh:
			raise RevolutFehler(_("Das Refresh-Token für Revolut fehlt."))
		antwort = self.sitzung.post(
			f"{self.basis}/auth/token",
			data={
				"grant_type": "refresh_token",
				"refresh_token": refresh,
				"client_id": self.e.revolut_client_id,
				"client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
				"client_assertion": self._nachweis(),
			},
			timeout=ZEITLIMIT,
		)
		if not antwort.ok:
			raise RevolutFehler(_("Anmeldung bei Revolut abgelehnt (HTTP {0}).").format(antwort.status_code))
		daten = antwort.json()
		token = daten.get("access_token")
		if not token:
			raise RevolutFehler(_("Revolut hat kein Zugriffs-Token geliefert."))
		# Etwas früher erneuern, als Revolut es verlangt.
		frappe.cache.set_value(
			TOKEN_CACHE, token, expires_in_sec=max(60, int(daten.get("expires_in", 2400)) - 120)
		)
		return token

	def _get(self, pfad: str, params=None):
		antwort = self.sitzung.get(
			f"{self.basis}{pfad}",
			params=params,
			headers={"Authorization": f"Bearer {self.zugriff()}"},
			timeout=ZEITLIMIT,
		)
		if antwort.status_code == 401:
			frappe.cache.delete_value(TOKEN_CACHE)
		if not antwort.ok:
			raise RevolutFehler(
				_("Revolut antwortet mit HTTP {0} auf {1}.").format(antwort.status_code, pfad)
			)
		return antwort

	def _seiten(self, pfad: str, params: dict, datumsfeld: str, groesse: int):
		"""Blättert rückwärts: nächste Seite bis zum Zeitpunkt des letzten Eintrags."""
		params = dict(params, count=groesse)
		gesehen = set()
		while True:
			seite = self._get(pfad, params).json()
			neu = [x for x in seite if x.get("id") not in gesehen]
			yield from neu
			gesehen.update(x.get("id") for x in seite)
			if len(seite) < groesse or not neu:
				return
			params["to"] = seite[-1].get(datumsfeld)

	def transaktionen(self, ab: str):
		return self._seiten("/transactions", {"from": ab}, "created_at", SEITE)

	def ausgaben(self, ab: str):
		return self._seiten("/expenses", {"from": ab}, "expense_date", 500)

	def beleg(self, ausgabe_id: str, beleg_id: str) -> tuple[bytes, str]:
		antwort = self._get(f"/expenses/{ausgabe_id}/receipts/{beleg_id}/content")
		return antwort.content, antwort.headers.get("Content-Type", "application/octet-stream")


def umsaetze_aus(transaktion: dict, konto_id: str | None) -> list[umsaetze.Umsatz]:
	"""Abgeschlossene Umsätze eines Kontos; jede Buchungszeile (leg) wird ein Umsatz."""
	if transaktion.get("state") != "completed":
		return []
	ergebnis = []
	beine = [b for b in transaktion.get("legs") or [] if not konto_id or b.get("account_id") == konto_id]
	for bein in beine:
		menge = betrag(bein.get("amount"))
		if not menge:
			continue
		gegen = bein.get("counterparty") or {}
		haendler = (transaktion.get("merchant") or {}).get("name") or ""
		text = " ".join(t for t in (bein.get("description"), transaktion.get("reference"), haendler) if t)
		kennung = transaktion["id"] if len(beine) == 1 else f"{transaktion['id']}:{bein.get('leg_id')}"
		ergebnis.append(
			umsaetze.Umsatz(
				kennung=kennung,
				datum=str(getdate(transaktion.get("completed_at") or transaktion.get("created_at"))),
				betrag=menge,
				waehrung=bein.get("currency") or "EUR",
				text=text,
				referenz=transaktion.get("reference") or "",
				partner=gegen.get("name") or haendler,
				partner_iban=(gegen.get("account") or {}).get("iban", "")
				if isinstance(gegen.get("account"), dict)
				else "",
			)
		)
	return ergebnis


ENDUNG = {
	"application/pdf": "pdf",
	"image/jpeg": "jpg",
	"image/png": "png",
	"image/webp": "webp",
	"image/gif": "gif",
}


def belege_abholen(api: Revolut, ab: str, company: str) -> int:
	neu = 0
	for ausgabe in api.ausgaben(ab):
		for beleg_id in ausgabe.get("receipt_ids") or []:
			if frappe.db.exists("TC Beleg", {"revolut_ausgabe": f"{ausgabe['id']}/{beleg_id}"}):
				continue
			inhalt, typ = api.beleg(ausgabe["id"], beleg_id)
			endung = ENDUNG.get(typ.split(";")[0].strip().lower())
			if not endung:
				frappe.log_error(title="TC Revolut: Beleg mit unbekanntem Dateityp", message=typ)
				continue
			datei = frappe.get_doc(
				{
					"doctype": "File",
					"file_name": f"revolut-{ausgabe['id']}-{beleg_id}.{endung}",
					"content": inhalt,
					"is_private": 1,
				}
			).insert(ignore_permissions=True)
			beleg = frappe.get_doc(
				{
					"doctype": "TC Beleg",
					"quelle": "Revolut",
					"company": company,
					"revolut_ausgabe": f"{ausgabe['id']}/{beleg_id}",
					"revolut_transaktion": ausgabe.get("transaction_id"),
					"datei": datei.file_url,
				}
			).insert(ignore_permissions=True)
			datei.db_set({"attached_to_doctype": "TC Beleg", "attached_to_name": beleg.name})
			neu += 1
	return neu


def _commit():
	# In Tests rollt der Testlauf zurück; dort nicht festschreiben.
	if not frappe.in_test:
		frappe.db.commit()


def abrufen(sitzung=None) -> dict | None:
	"""Stündlich: Umsätze und Belege holen. Nur wenn der Schalter in den Einstellungen an ist."""
	e = einstellungen()
	if not e.revolut_aktiv:
		return None
	frappe.db.savepoint("tc_revolut_abruf")
	try:
		with automatik():
			if not e.revolut_bankkonto:
				raise RevolutFehler(_("In den TC Einstellungen fehlt das Bankkonto für Revolut."))
			api = Revolut(e, sitzung)
			letzter = get_datetime(e.revolut_letzter_abruf) if e.revolut_letzter_abruf else None
			ab = (
				getdate(add_days(letzter, -UEBERLAPPUNG_TAGE))
				if letzter
				else getdate(e.revolut_abruf_ab or add_days(now_datetime(), -30))
			)
			if e.revolut_abruf_ab and ab < getdate(e.revolut_abruf_ab):
				ab = getdate(e.revolut_abruf_ab)
			ab_text = str(ab)
			company = frappe.db.get_value("Bank Account", e.revolut_bankkonto, "company")
			ergebnis = {"umsaetze": 0, "belege": 0}
			for tx in api.transaktionen(ab_text):
				for umsatz in umsaetze_aus(tx, e.get("revolut_konto_id")):
					if umsaetze.anlegen(e.revolut_bankkonto, umsatz):
						ergebnis["umsaetze"] += 1
			ergebnis["belege"] = belege_abholen(api, ab_text, company)
			frappe.db.set_single_value("TC Einstellungen", "revolut_letzter_abruf", now_datetime())
			_commit()
		meldungen.herzschlag("up", f"Revolut: {ergebnis['umsaetze']} Umsätze, {ergebnis['belege']} Belege")
		return ergebnis
	except Exception as fehler:
		frappe.db.rollback(save_point="tc_revolut_abruf")
		frappe.log_error(title="TC Revolut-Abruf fehlgeschlagen")
		meldungen.raven_melden(f"Revolut-Abruf fehlgeschlagen: {type(fehler).__name__}: {fehler}")
		_commit()
		meldungen.herzschlag("down", "Revolut-Abruf fehlgeschlagen")
		return None
