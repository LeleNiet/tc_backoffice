// Nur Einträge zeigen, die das Konto lesen darf; Klick bleibt im Desk.
root_element.querySelectorAll(".eintrag").forEach((a) => {
	const ziel = a.dataset.ziel;
	const darf = a.dataset.typ === "Report" ? (frappe.boot.user.all_reports || {})[ziel] !== undefined : frappe.model.can_read(ziel);
	if (!darf) a.hidden = true;
	a.addEventListener("click", (e) => { if (!e.ctrlKey && !e.metaKey) { e.preventDefault(); frappe.set_route(a.getAttribute("href").replace(/^\/app\//, "")); } });
});
root_element.querySelectorAll(".karte").forEach((k) => { if (!k.querySelector(".eintrag:not([hidden])")) k.hidden = true; });

// Kennzahlen (einrichtung/kennzahlen.py): nur, was das Konto lesen darf; Klick öffnet die passende Liste.
const SYMBOLE = {
	blau: '<path d="M21 8 12 3 3 8v8l9 5 9-5z"/><path d="m3 8 9 5 9-5"/><path d="M12 13v8"/>',
	gruen: '<path d="M6 2.5h12v19l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6M9 16h3"/>',
	orange: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
	rot: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
	violett: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="m3.5 6 1.5 1.5L7.5 5M3.5 12l1.5 1.5 2.5-2.5M3.5 18l1.5 1.5 2.5-2.5"/>',
};
frappe.call("tc_backoffice.einrichtung.kennzahlen.werte").then(({ message }) => {
	const ort = root_element.querySelector(".zahlen");
	(message || []).forEach((k) => {
		const a = document.createElement("a");
		a.className = "zahl";
		a.dataset.ton = k.ton;
		a.href = "/app/" + frappe.router.slug(k.liste);
		a.innerHTML = `<span class="symbol"><svg viewBox="0 0 24 24" aria-hidden="true">${SYMBOLE[k.ton] || ""}</svg></span><span class="titel"></span><span class="wert"></span><span class="unter"></span>`;
		a.querySelector(".titel").textContent = k.titel;
		a.querySelector(".wert").textContent = k.wert;
		a.querySelector(".unter").textContent = k.unter;
		a.addEventListener("click", (e) => { if (!e.ctrlKey && !e.metaKey) { e.preventDefault(); frappe.set_route("List", k.liste, k.filter); } });
		ort.append(a);
	});
	ort.hidden = !ort.children.length;
});
