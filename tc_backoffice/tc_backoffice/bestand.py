"""BO-23: Träger, die es im Produkt schon gibt, als Kunde mit Abo übernehmen.

Der Abgleich (BO-09) legt für jeden Mandanten des Produkts einen „TC Mandantenstatus“ an, auch ohne
Kunden in ERPNext. Beim Umschalten wird jeder solche Mandant über seine Kundennummer zum Kunden:
Debitorennummer = Kundennummer des Produkts, Mandanten-ID und Kurzname vom Produkt, Haupt-Abo mit dem
Paket aus dem Produkt ab dem Vertragsbeginn (Vorgabe: nächster Monatserster).

Es wird kein Auftrag „mandant_anlegen“ erzeugt: Der Mandant besteht schon. Nichts wird still
übernommen: Mandanten im Zustand „test“ und Kundennummern außerhalb des Debitorenbereichs bleiben
offen und erscheinen mit Grund in der Liste der offenen Bestandsträger.
"""

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from tc_backoffice import abo as abo_modul
from tc_backoffice.abgleich import kunde_zur_nummer
from tc_backoffice.abgleich import uebernehmen as status_uebernehmen
from tc_backoffice.einrichtung.debitoren import DEBITOR_ENDE
from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.produkt import aufruf

ROLLEN = ("TC Geschäftsführung", "System Manager")


def _rechte():
	if not set(ROLLEN) & set(frappe.get_roles()):
		frappe.throw(_("Bestandsträger übernimmt nur die Geschäftsführung."), frappe.PermissionError)


def hinderungsgrund(nummer: str, zustand: str | None = None) -> str | None:
	"""Warum ein Mandant nicht übernommen werden kann, sonst None."""
	if zustand == "test":
		return _("Testmandant im Produkt")
	start = frappe.db.get_single_value("TC Einstellungen", "debitor_start") or 10000
	if not str(nummer).isdigit() or not start <= int(nummer) <= DEBITOR_ENDE:
		return _("Kundennummer {0} liegt nicht im Debitorenbereich {1} bis {2}").format(nummer, start, DEBITOR_ENDE)
	vergeben = frappe.db.get_value(
		"Party Account", {"parenttype": "Customer", "company": firma(), "debtor_creditor_number": nummer}, "parent"
	)
	if vergeben:
		return _("Debitorennummer {0} gehört schon dem Kunden {1}").format(nummer, vergeben)
	return None


@frappe.whitelist()
def offene() -> list[dict]:
	"""Mandanten des Produkts ohne Kunden in ERPNext, je mit Grund, falls sie nicht übernommen werden können."""
	_rechte()
	zeilen = frappe.get_all(
		"TC Mandantenstatus",
		filters={"kunde": ("is", "not set")},
		fields=["kundennummer", "kurzname", "zustand", "paket"],
		order_by="kundennummer",
	)
	for z in zeilen:
		z["grund"] = hinderungsgrund(z.kundennummer, z.zustand)
	return zeilen


def naechster_monatserster(tag=None):
	return abo_modul.naechster_monatserster(getdate(tag or nowdate()))


@frappe.whitelist()
def uebernehmen(kundennummer: str, laufzeit: str = abo_modul.MONAT, vertragsbeginn=None) -> dict:
	"""Einen Mandanten als Kunden mit Haupt-Abo anlegen. Wiederholbar: ein schon verknüpfter Kunde
	wird zurückgegeben."""
	_rechte()
	vorhanden = kunde_zur_nummer(kundennummer)
	if vorhanden:
		if frappe.db.exists("TC Mandantenstatus", kundennummer):
			frappe.db.set_value("TC Mandantenstatus", kundennummer, "kunde", vorhanden, update_modified=False)
		return {"kunde": vorhanden, "abo": None, "neu": False}
	_status, m = aufruf("GET", f"/mandanten/{kundennummer}")
	grund = hinderungsgrund(kundennummer, m.get("zustand"))
	if grund:
		frappe.throw(grund)
	paket = (m.get("paket") or {}).get("aktuell")
	if not paket:
		frappe.throw(_("Der Mandant {0} hat im Produkt kein Paket.").format(kundennummer))
	company = firma()
	kunde = frappe.get_doc(
		{
			"doctype": "Customer",
			"customer_name": m.get("name") or m.get("kurzname") or kundennummer,
			"customer_type": "Company",
			"tc_kurzname": m.get("kurzname"),
			"tc_mandant_id": m.get("mandant_id"),
			"tc_rechnungsempfaenger": "Zentral",
			# Sichere Vorgabe: Überweisung. Lastschrift erst mit Mandat (BO-16).
			"tc_zahlungsweg": "Überweisung",
			"accounts": [
				{
					"company": company,
					"account": frappe.get_cached_value("Company", company, "default_receivable_account"),
					"debtor_creditor_number": str(kundennummer),
				}
			],
		}
	).insert(ignore_permissions=True)
	abo = abo_modul.abo_anlegen(kunde.name, paket, laufzeit, vertragsbeginn or naechster_monatserster())
	status_uebernehmen(m)
	return {"kunde": kunde.name, "abo": abo, "neu": True}


@frappe.whitelist()
def alle_uebernehmen(laufzeit: str = abo_modul.MONAT, vertragsbeginn=None) -> dict:
	"""Alle offenen Mandanten übernehmen, die übernommen werden können. Ein Fehler hält die anderen
	nicht auf; er steht im Ergebnis und im Fehlerprotokoll."""
	_rechte()
	ergebnis = {"uebernommen": [], "offen": [], "fehler": []}
	for z in offene():
		if z.grund:
			ergebnis["offen"].append({"kundennummer": z.kundennummer, "grund": z.grund})
			continue
		frappe.db.savepoint("bestand")
		try:
			ergebnis["uebernommen"].append(uebernehmen(z.kundennummer, laufzeit, vertragsbeginn) | {"kundennummer": z.kundennummer})
		except Exception as fehler:
			frappe.db.rollback(save_point="bestand")
			frappe.log_error(title=f"TC Bestandsträger {z.kundennummer}", message=frappe.get_traceback())
			ergebnis["fehler"].append({"kundennummer": z.kundennummer, "fehler": str(fehler)})
	return ergebnis
