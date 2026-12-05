// Lohnbericht: Monat als JJJJ-MM, Vorgabe Vormonat
frappe.query_reports["TC Lohnbericht"] = {
	filters: [
		{
			fieldname: "monat",
			label: __("Monat (JJJJ-MM)"),
			fieldtype: "Data",
			default: frappe.datetime.add_months(frappe.datetime.month_start(), -1).slice(0, 7),
			reqd: 1,
		},
	],
};
