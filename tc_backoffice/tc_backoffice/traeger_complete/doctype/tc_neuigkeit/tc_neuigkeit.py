import frappe
from frappe import _
from frappe.model.document import Document

from tc_backoffice.neuigkeiten import neuigkeit_uebergeben, reiner_text

INHALT = ("titel", "text", "funktion")


class TCNeuigkeit(Document):
	"""Eintrag „Was ist neu?“: Entwurf → veröffentlicht → zurückgezogen (→ wieder veröffentlicht).

	Bearbeitet wird nur im Entwurf, wie im Produkt. Jede Änderung am Inhalt geht als Auftrag ans Produkt.
	"""

	def validate(self):
		self.titel = reiner_text(self.titel, _("Titel"), 120)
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
		if vorher and self.zustand != "Entwurf" and any(self.has_value_changed(f) for f in INHALT):
			frappe.throw(_("Bearbeitet wird nur im Entwurf."))

	def on_update(self):
		vorher = self.get_doc_before_save()
		if not vorher or any(self.has_value_changed(f) for f in INHALT):
			neuigkeit_uebergeben(self)

	def on_trash(self):
		if self.zustand != "Entwurf" or self.stand_im_produkt:
			frappe.throw(_("Gelöscht wird nur ein Entwurf, der noch nicht im Produkt ist. Sonst: zurückziehen."))
