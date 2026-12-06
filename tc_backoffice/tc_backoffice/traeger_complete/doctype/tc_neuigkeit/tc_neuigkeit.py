import frappe
from frappe import _
from frappe.model.document import Document

from tc_backoffice.neuigkeiten import neuigkeit_pruefen, neuigkeit_uebergeben

INHALT = ("art", "titel", "text", "funktion")


class TCNeuigkeit(Document):
	"""Eintrag „Was ist neu?“: Entwurf → veröffentlicht → zurückgezogen → (wieder) Entwurf, wie im Produkt.

	Bearbeitet wird nur im Entwurf. Gelöscht wird nie, was schon im Produkt ist. Jede Änderung am Inhalt geht als
	Auftrag ans Produkt.
	"""

	def validate(self):
		if not self.is_new() and not self.art:
			self.art = "Neu"  # Einträge von vor dem Feld „Art“
		neuigkeit_pruefen(self)
		self.funktion = (self.funktion or "").strip() or None
		if self.is_new():
			self.zustand = "Entwurf"
			return
		vorher = self.get_doc_before_save()
		if vorher and not self.flags.tc_aktion and vorher.zustand != self.zustand:
			frappe.throw(_("Der Zustand ändert sich nur über „Veröffentlichen“, „Zurückziehen“ und „Wieder zum Entwurf“."))
		if vorher and self.zustand != "Entwurf" and self._inhalt_geaendert(vorher):
			frappe.throw(_("Der Eintrag ist inzwischen kein Entwurf mehr und lässt sich nicht bearbeiten."))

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
