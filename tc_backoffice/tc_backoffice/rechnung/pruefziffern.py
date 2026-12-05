"""Prüfziffern für IBAN, Gläubiger-ID (beide ISO 7064 Mod 97-10) und Leitweg-ID (KoSIT, Mod 97-10)."""

import re


def _zahl(text: str) -> int:
	"""Buchstaben werden zu Zahlen (A = 10 … Z = 35), Ziffern bleiben."""
	return int("".join(str(int(z, 36)) for z in text))


def ohne_leerzeichen(text: str | None) -> str:
	return re.sub(r"\s+", "", text or "").upper()


def iban_gueltig(iban: str | None) -> bool:
	iban = ohne_leerzeichen(iban)
	if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}", iban):
		return False
	if iban.startswith("DE") and len(iban) != 22:
		return False
	return _zahl(iban[4:] + iban[:4]) % 97 == 1


def glaeubiger_id_gueltig(gid: str | None) -> bool:
	"""SEPA-Gläubiger-Identifikationsnummer, z. B. DE98ZZZ09999999999.

	Die Geschäftsbereichskennung (Stelle 5 bis 7) zählt für die Prüfziffer nicht mit.
	"""
	gid = ohne_leerzeichen(gid)
	if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{3}[A-Z0-9]{1,28}", gid):
		return False
	if gid.startswith("DE") and len(gid) != 18:
		return False
	return _zahl(gid[7:] + gid[:4]) % 97 == 1


LEITWEG_MUSTER = re.compile(r"^[0-9]{2,12}(-[0-9A-Z]{1,30})?-[0-9]{2}$")


def leitweg_id_gueltig(leitweg_id: str | None) -> bool:
	"""Leitweg-ID: Grobadressierung, optional Feinadressierung, zweistellige Prüfziffer."""
	wert = (leitweg_id or "").strip().upper()
	if not LEITWEG_MUSTER.match(wert):
		return False
	vorne, pruefziffer = wert.rsplit("-", 1)
	erwartet = 98 - (_zahl(vorne.replace("-", "") + "00") % 97)
	return erwartet == int(pruefziffer)
