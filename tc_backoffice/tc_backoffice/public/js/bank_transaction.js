// BO-17: Vorschlag der Zuordnung freigeben. Ohne Klick eines Menschen wird nichts gebucht.
frappe.ui.form.on("Bank Transaction", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1 || frm.doc.tc_zuordnung !== "Vorschlag" || !(frm.doc.unallocated_amount > 0)) return;
		frm.add_custom_button(__("Vorschlag buchen"), () => {
			frappe.confirm(
				__("Zahlung zu {0} {1} buchen und mit diesem Umsatz abgleichen?", [__(frm.doc.tc_vorschlag_typ), frm.doc.tc_vorschlag]),
				() =>
					frappe
						.call({
							method: "tc_backoffice.bank_belege.zuordnung.vorschlag_buchen",
							args: { bank_transaction: frm.doc.name },
							freeze: true,
						})
						.then((r) => {
							frappe.show_alert({ message: __("Zahlung {0} gebucht", [r.message]), indicator: "green" });
							frm.reload_doc();
						})
			);
		}).addClass("btn-primary");
	},
});
