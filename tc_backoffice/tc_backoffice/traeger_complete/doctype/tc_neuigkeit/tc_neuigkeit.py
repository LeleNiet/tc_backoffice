import frappe
from frappe import _
from frappe.model.document import Document

from tc_backoffice.neuigkeiten import neuigkeit_uebergeben, reiner_text

INHALT = ("art", "titel", "text", "funktion")


class TCNeuigkeit(Document):
	"""Eintrag „Was ist neu?“: Entwurf → veröffentlicht → zurückgezogen (→ wieder veröffentlicht).

	Bearbeitet wird nur im Entwurf, wie im Produkt. Jede Änderung am Inhalt geht als Auftrag ans Produkt.
	"""

	def validate(self):
		# Einträge von vor dem Feld „Art“ gelten als „Neu“
		self.art = self.art or "Neu"
		self.titel = reiner_text(self.titel, _("Titel"), 120)
		if "\n" in self.titel or "\r" in self.titel:
			frappe.throw(_("Der Titel ist einzeilig."))
		self.text = reiner_text(self.text, _("Text"), 4000)
		self.funktion = (self.funktion or "").strip() or None
		if not self.titel or not self.text:
			frappe.throw(_("Titel und Text sind Pflicht."))
		if self.is_new():
			self.zustand = "Entwurf"
			return
		vorher = self.get_doc_before_save()
		if vorher and not self.flags.tc_aktion and vorher.zustand != self.zustand:
			frappe.throw(_("Der Zustand ändert sich nur über „Veröffentlichen“ und „Zurückziehen“."))
		if vorher and self.zustand != "Entwurf" and self._inhalt_geaendert(vorher):
			frappe.throw(_("Bearbeitet wird nur im Entwurf."))

	def _inhalt_geaendert(self, vorher) -> bool:
		# Die nachgetragene Art eines Eintrags von vor dem Feld „Art“ ist keine Änderung am Inhalt
		return any(self.has_value_changed(f) and not (f == "art" and not vorher.art) for f in INHALT)

	def on_update(self):
		vorher = self.get_doc_before_save()
		if not vorher or self._inhalt_geaendert(vorher):
			neuigkeit_uebergeben(self)

	def on_trash(self):
		if self.zustand != "Entwurf" or self.stand_im_produkt:
			frappe.throw(_("Gelöscht wird nur ein Entwurf, der noch nicht im Produkt ist. Sonst: zurückziehen."))
