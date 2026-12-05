// Lastschriftgebühren je Monat: Zeitraum nach Einzugstag
frappe.query_reports["TC Lastschriftgebuehren"] = {
	filters: [
		{ fieldname: "von", label: __("Von"), fieldtype: "Date" },
		{ fieldname: "bis", label: __("Bis"), fieldtype: "Date" },
	],
};
