// Nur Einträge zeigen, die das Konto lesen darf; Klick bleibt im Desk.
root_element.querySelectorAll(".eintrag").forEach((a) => {
	const ziel = a.dataset.ziel;
	const darf = a.dataset.typ === "Report" ? (frappe.boot.user.all_reports || {})[ziel] !== undefined
		: a.dataset.typ === "Page" ? !!(frappe.boot.page_info || {})[ziel]
		: frappe.model.can_read(ziel);
	if (!darf) a.hidden = true;
	a.addEventListener("click", (e) => { if (!e.ctrlKey && !e.metaKey) { e.preventDefault(); frappe.set_route(a.getAttribute("href").replace(/^\/app\//, "")); } });
});
root_element.querySelectorAll(".karte").forEach((k) => { if (!k.querySelector(".eintrag:not([hidden])")) k.hidden = true; });
