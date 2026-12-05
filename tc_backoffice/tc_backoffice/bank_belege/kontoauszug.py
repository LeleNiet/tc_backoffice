"""Kontoauszug als Datei: CAMT.053 (ISO 20022), wie ihn Revolut und deutsche Banken als XML liefern.

CSV und Excel liest ERPNext selbst ein (Bank Statement Import); die Zuordnung greift dort ebenso,
weil sie am Einreichen jedes Kontoumsatzes hängt.
"""

import hashlib
import xml.etree.ElementTree as ET
from decimal import Decimal

from tc_backoffice.bank_belege.geld import betrag
from tc_backoffice.bank_belege.umsaetze import Umsatz


class AuszugFehler(Exception):
	pass


def _text(element, pfad: str) -> str:
	if element is None:
		return ""
	gefunden = element.find(pfad)
	return (gefunden.text or "").strip() if gefunden is not None and gefunden.text else ""


def lesen(daten: bytes | str) -> list[Umsatz]:
	if isinstance(daten, str):
		daten = daten.encode()
	if b"<!DOCTYPE" in daten[:2000] or b"<!ENTITY" in daten:
		raise AuszugFehler("Die Datei enthält DTD-Angaben und wird nicht gelesen.")
	try:
		wurzel = ET.fromstring(daten)
	except ET.ParseError as fehler:
		raise AuszugFehler(f"Keine gültige XML-Datei: {fehler}")
	if "camt.053" not in (wurzel.tag or ""):
		raise AuszugFehler("Die Datei ist kein CAMT.053-Kontoauszug.")
	umsaetze = []
	for ntry in wurzel.iterfind(".//{*}Ntry"):
		status = _text(ntry, "{*}Sts/{*}Cd") or _text(ntry, "{*}Sts")
		if status and status != "BOOK":
			continue
		menge = betrag(_text(ntry, "{*}Amt"))
		if menge is None:
			continue
		waehrung = ntry.find("{*}Amt").get("Ccy", "EUR")
		if _text(ntry, "{*}CdtDbtInd") == "DBIT":
			menge = -menge
		datum = (
			_text(ntry, "{*}BookgDt/{*}Dt")
			or _text(ntry, "{*}BookgDt/{*}DtTm")[:10]
			or _text(ntry, "{*}ValDt/{*}Dt")
		)
		tx = ntry.find("{*}NtryDtls/{*}TxDtls")
		zwecke = [z.text.strip() for z in ntry.iterfind(".//{*}Ustrd") if z.text]
		referenz = _text(tx, "{*}Refs/{*}EndToEndId")
		if referenz == "NOTPROVIDED":
			referenz = ""
		gegen = "Dbtr" if menge > 0 else "Cdtr"
		partner = _text(tx, f"{{*}}RltdPties/{{*}}{gegen}/{{*}}Nm") or _text(
			tx, f"{{*}}RltdPties/{{*}}{gegen}/{{*}}Pty/{{*}}Nm"
		)
		partner_iban = _text(tx, f"{{*}}RltdPties/{{*}}{gegen}Acct/{{*}}Id/{{*}}IBAN")
		text = " ".join(zwecke) or _text(ntry, "{*}AddtlNtryInf")
		kennung = _text(ntry, "{*}AcctSvcrRef") or _text(ntry, "{*}NtryRef")
		if not kennung:
			roh = "|".join([datum, str(menge), waehrung, referenz, text, partner_iban])
			kennung = "CAMT-" + hashlib.sha256(roh.encode()).hexdigest()[:24]
		umsaetze.append(
			Umsatz(kennung, datum, Decimal(menge), waehrung, text, referenz, partner, partner_iban)
		)
	return umsaetze
