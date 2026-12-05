"""Centgenaue Beträge: immer Decimal, nie float rechnen."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")


def betrag(wert) -> Decimal | None:
	"""Wandelt Zahl oder Text („1.234,56“, „1234.56“, 12.5) in einen auf Cent gerundeten Betrag."""
	if wert is None or wert == "":
		return None
	if isinstance(wert, Decimal):
		d = wert
	elif isinstance(wert, int | float):
		# repr statt float-Arithmetik: 0.1 bleibt 0.1
		d = Decimal(repr(wert))
	else:
		text = str(wert).strip().replace("€", "").replace("EUR", "").replace(" ", "")
		if "," in text and "." in text:
			# Das spätere Zeichen ist das Dezimalzeichen.
			if text.rfind(",") > text.rfind("."):
				text = text.replace(".", "").replace(",", ".")
			else:
				text = text.replace(",", "")
		elif "," in text:
			text = text.replace(",", ".")
		try:
			d = Decimal(text)
		except InvalidOperation:
			return None
	return d.quantize(CENT, rounding=ROUND_HALF_UP)


def gleich(a, b, toleranz=Decimal("0")) -> bool:
	a, b = betrag(a), betrag(b)
	if a is None or b is None:
		return False
	return abs(a - b) <= betrag(toleranz or 0)
