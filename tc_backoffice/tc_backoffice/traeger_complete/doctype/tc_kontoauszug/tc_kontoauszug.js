frappe.ui.form.on("TC Kontoauszug", {
	refresh(frm) {
		if (!frm.is_new() && frm.doc.status !== "Eingelesen") {
			frm.add_custom_button(__("Einlesen"), () =>
				frm.call({ doc: frm.doc, method: "einlesen", freeze: true }).then(() => frm.reload_doc())
			).addClass("btn-primary");
		}
		if (frm.doc.status === "Eingelesen") {
			frm.add_custom_button(__("Kontoumsätze"), () =>
				frappe.set_route("List", "Bank Transaction", { bank_account: frm.doc.bank_account })
			);
		}
	},
});
