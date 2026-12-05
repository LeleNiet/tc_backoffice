import json

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime

from tc_backoffice.bank_belege import entwurf, ki, pruefung
from tc_backoffice.bank_belege.freigabe import automatik
from tc_backoffice.bank_belege.geld import betrag
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen

E_RECHNUNG_KENNUNGEN = (b"factur-x.xml", b"zugferd-invoice.xml", b"xrechnung.xml", b"ZUGFeRD-invoice.xml")


class TCBeleg(Document):
	def validate(self):
		if self.iban:
			self.iban = pruefung.normalisiere_iban(self.iban)
		if self.ust_id:
			self.ust_id = pruefung.normalisiere_ust_id(self.ust_id)
		if self.status in ("Ausgelesen", "Geprüft", "Prüfung offen") and not self.flags.ohne_pruefung:
			pruefung.pruefen(self)
			self.status = "Prüfung offen" if self.hinweise else "Geprüft"

	def after_insert(self):
		if self.status == "Neu" and einstellungen().ki_aktiv:
			frappe.enqueue(
				"tc_backoffice.traeger_complete.doctype.tc_beleg.tc_beleg.auslesen_im_hintergrund",
				beleg=self.name,
				enqueue_after_commit=True,
			)

	def datei_lesen(self) -> tuple[str, bytes]:
		datei = frappe.get_doc("File", {"file_url": self.datei})
		inhalt = datei.get_content()
		return datei.file_name or self.datei, inhalt.encode() if isinstance(inhalt, str) else inhalt

	def ist_e_rechnung(self, name: str, daten: bytes) -> bool:
		if name.lower().endswith(".xml"):
			return True
		return name.lower().endswith(".pdf") and any(k in daten for k in E_RECHNUNG_KENNUNGEN)

	def daten_uebernehmen(self, daten: dict):
		"""Übernimmt die festen Felder der KI. Beträge centgenau, Daten als Datum."""
		for feld in ("lieferant_name", "ust_id", "iban", "rechnungsnummer"):
			self.set(feld, (daten.get(feld) or "").strip() or None)
		for feld in ("datum", "faellig"):
			try:
				self.set(feld, getdate(daten.get(feld)) if daten.get(feld) else None)
			except Exception:
				self.set(feld, None)
				daten.setdefault("unsichere_felder", []).append(feld)
		waehrung = (daten.get("waehrung") or "EUR").upper()
		self.waehrung = waehrung if frappe.db.exists("Currency", waehrung) else "EUR"
		for feld in ("netto", "steuer", "brutto"):
			wert = betrag(daten.get(feld))
			self.set(feld, None if wert is None else float(wert))
		self.set("positionen", [])
		for p in daten.get("positionen") or []:
			self.append(
				"positionen",
				{
					"beschreibung": (p.get("beschreibung") or "-")[:140],
					"menge": p.get("menge") if p.get("menge") is not None else 1,
					"einzelpreis": None if p.get("einzelpreis") is None else float(betrag(p["einzelpreis"])),
					"betrag": float(betrag(p.get("betrag")) or 0),
					"steuersatz": p.get("steuersatz") if p.get("steuersatz") is not None else 0,
				},
			)
		self.unsichere_felder = ", ".join(sorted(set(daten.get("unsichere_felder") or []))) or None
		self.ki_rohdaten = json.dumps(daten, ensure_ascii=False, indent=1)
		self.ki_zeitpunkt = now_datetime()
		self.status = "Ausgelesen"

	@frappe.whitelist()
	def auslesen(self):
		"""Liest den Beleg aus (KI) und prüft ihn. Bucht nichts."""
		self.check_permission("write")
		with automatik():
			name, daten = self.datei_lesen()
			if self.ist_e_rechnung(name, daten):
				self.status = "E-Rechnung"
				self.hinweise = _(
					"E-Rechnung (XRechnung oder ZUGFeRD): bitte über „E Invoice Import“ exakt einlesen, ohne KI."
				)
				self.save()
				return
			try:
				self.daten_uebernehmen(ki.auslesen(name, daten))
			except ki.KIFehler as fehler:
				self.status = "Fehler"
				self.hinweise = str(fehler)
				self.flags.ohne_pruefung = True
			self.save()

	@frappe.whitelist()
	def pruefen(self):
		self.check_permission("write")
		if self.status in ("Neu", "Fehler", "E-Rechnung"):
			frappe.throw(_("Der Beleg ist noch nicht ausgelesen."))
		if self.status in ("Entwurf angelegt", "Gebucht"):
			frappe.throw(_("Der Beleg ist schon weitergegeben."))
		self.status = "Ausgelesen"
		self.save()

	@frappe.whitelist()
	def entwurf_anlegen(self):
		"""Legt die Eingangsrechnung als Entwurf an. Gebucht wird dort von Hand."""
		self.check_permission("write")
		if self.status not in ("Geprüft", "Prüfung offen"):
			frappe.throw(_("Erst auslesen und prüfen."))
		pruefung.pruefen(self)
		name = entwurf.anlegen(self)
		self.purchase_invoice = name
		self.status = "Entwurf angelegt"
		self.flags.ohne_pruefung = True
		self.save()
		return name


def auslesen_im_hintergrund(beleg: str):
	doc = frappe.get_doc("TC Beleg", beleg)
	if doc.status != "Neu":
		return
	try:
		doc.auslesen()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title=f"TC Beleg {beleg}: Auslesen fehlgeschlagen")
