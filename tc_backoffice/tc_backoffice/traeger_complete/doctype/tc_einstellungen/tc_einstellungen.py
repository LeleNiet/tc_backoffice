import frappe
from frappe import _
from frappe.model.document import Document


class TCEinstellungen(Document):
	"""Zentrale Einstellungen des Backoffice. Werte des Plans vom 4.12.2026 als Vorgabe."""

	def validate(self):
		if not 0 <= (self.jahresvertrag_nachlass or 0) < 100:
			frappe.throw(_("Der Nachlass muss zwischen 0 und unter 100 % liegen."))
		if (self.jahresvertrag_monate or 0) < 1:
			frappe.throw(_("Die Laufzeit des Jahresvertrags muss mindestens einen Monat betragen."))
		if (self.rechnung_obergrenze or 0) <= 0:
			frappe.throw(_("Die Obergrenze je Rechnung muss größer als 0 sein."))
		if not 0 <= (self.abweichung_vormonat or 0) <= 1000:
			frappe.throw(_("Die zulässige Abweichung muss zwischen 0 und 1000 % liegen."))
		if self.revolut_lastschrift_aktiv and not self.revolut_aktiv:
			frappe.throw(_("Die Lastschrift setzt die Anbindung an Revolut voraus."))


def einstellungen() -> "TCEinstellungen":
	"""Gelesene Einstellungen, im Cache von Frappe."""
	return frappe.get_cached_doc("TC Einstellungen")


def dienst_aktiv(dienst: str) -> bool:
	"""Schalter eines externen Dienstes, z. B. dienst_aktiv("produkt")."""
	return bool(einstellungen().get(f"{dienst}_aktiv"))
