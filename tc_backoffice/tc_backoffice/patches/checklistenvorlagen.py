"""BO-19: Die einzelnen „Zugänge“ (TC Zugang) weichen den Checklisten-Vorlagen je Rolle (TC Checklistenvorlage).

Die Zugänge waren nur Vorschläge aus der Einrichtung; die Vorlagen legt `einrichten()` neu an.
"""

import frappe


def execute():
	if frappe.db.exists("DocType", "TC Zugang"):
		frappe.delete_doc("DocType", "TC Zugang", ignore_missing=True, force=True)
