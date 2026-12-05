// BO-07: Gekündigt wird nur über die eigene App (Enddatum, anteilige Grundgebühr).
frappe.ui.form.on("Subscription", {
	onload(frm) {
		if (frm.is_new() && !(frm.doc.plans || []).length) frm.trigger("tc_abo_art");
	},
	tc_abo_art(frm) {
		// Haupt-Abo mit Grundgebühr, Neben-Abo mit dem Platzhalter über 0 €
		if (!frm.is_new()) return;
		const plan = frm.doc.tc_abo_art === "Neben-Abo" ? "Platzhalter 0 €" : "Grundgebühr";
		frm.clear_table("plans");
		frm.add_child("plans", { plan: plan, qty: 1 });
		frm.refresh_field("plans");
	},
	refresh(frm) {
		frm.remove_custom_button(__("Cancel Subscription"), __("Actions"));
		frm.remove_custom_button(__("Restart Subscription"), __("Actions"));
		if (frm.is_new() || frm.doc.status === "Cancelled" || frm.doc.tc_kuendigung_zum) return;
		if (!frm.perm[0] || !frm.perm[0].write) return;
		frm.add_custom_button(__("Kündigen"), () => {
			const d = new frappe.ui.Dialog({
				title: __("Abo kündigen"),
				fields: [
					{ fieldname: "eingang", fieldtype: "Date", label: __("Kündigung eingegangen am"), reqd: 1, default: frappe.datetime.get_today() },
					{
						fieldname: "zum",
						fieldtype: "Date",
						label: __("Kündigen zum"),
						description: __("Leer: frühestmöglich. Monatsvertrag: zum 15. oder Monatsende, mindestens ein Monat Frist. Jahresvertrag: zum Laufzeitende."),
					},
				],
				primary_action_label: __("Kündigen"),
				primary_action(werte) {
					frappe
						.call("tc_backoffice.abo.kuendigen", { abo: frm.doc.name, eingang: werte.eingang, zum: werte.zum })
						.then((r) => {
							d.hide();
							frappe.show_alert({ message: __("Gekündigt zum {0}", [frappe.datetime.str_to_user(r.message.zum)]), indicator: "green" });
							frm.reload_doc();
						});
				},
			});
			d.show();
		}, __("Actions"));
	},
});
