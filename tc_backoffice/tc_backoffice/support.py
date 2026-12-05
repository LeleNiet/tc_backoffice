"""BO-05: Helpdesk mit dem Kundenstamm abgleichen.

Helpdesk führt eigene Kunden („HD Customer“) und setzt das Kundenfeld eines Tickets aus dem
Kontakt des Absenders (Einstellung auto_set_customer_from_contact). Deshalb gibt es zu jedem
ERPNext-Kunden einen gleichnamigen HD-Kunden, und jeder Kontakt eines Kunden ist auch mit dem
HD-Kunden verknüpft.
"""

import frappe


def _helpdesk_da() -> bool:
	return bool(frappe.db.exists("DocType", "HD Customer"))


def kunde_abgleichen(doc, method=None):
	"""Hook an Customer.on_update: HD-Kunde gleichen Namens anlegen und verknüpfen."""
	if not _helpdesk_da():
		return
	name = doc.customer_name
	if frappe.db.exists("HD Customer", name):
		if frappe.db.get_value("HD Customer", name, "erpnext_customer") != doc.name:
			frappe.db.set_value("HD Customer", name, "erpnext_customer", doc.name)
		return
	frappe.get_doc({"doctype": "HD Customer", "customer_name": name, "erpnext_customer": doc.name}).insert(
		ignore_permissions=True
	)


def kontakt_abgleichen(doc, method=None):
	"""Hook an Contact.validate: Kontakte eines Kunden auch mit dessen HD-Kunden verknüpfen."""
	if not _helpdesk_da():
		return
	vorhanden = {(l.link_doctype, l.link_name) for l in doc.links}
	for link in list(doc.links):
		if link.link_doctype != "Customer":
			continue
		hd = frappe.db.get_value("HD Customer", {"erpnext_customer": link.link_name}, "name")
		if hd and ("HD Customer", hd) not in vorhanden:
			doc.append("links", {"link_doctype": "HD Customer", "link_name": hd})
			vorhanden.add(("HD Customer", hd))


def alle_kunden_abgleichen():
	if not _helpdesk_da():
		return
	for kunde in frappe.get_all("Customer", fields=["name", "customer_name"]):
		kunde_abgleichen(frappe._dict(kunde))
