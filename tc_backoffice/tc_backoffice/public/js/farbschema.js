// Hell oder Dunkel: Die Wahl im Desk gilt auch für CRM, Helpdesk und Lernen.
//
// Diese Oberflächen kennen die Wahl am Benutzer nicht. Sie merken sich Hell/Dunkel im Browser und folgen ohne
// gemerkten Wert dem Betriebssystem: Auf einem dunkel eingestellten Rechner erschien das CRM dunkel, obwohl im
// Desk „Hell“ gewählt war. Der Desk schreibt deshalb seine Wahl in dieselben Schlüssel des Browsers
// („theme“ von CRM und Helpdesk, „themePreference“ von Lernen), beim Laden und bei jedem Wechsel.
(function () {
	const WAHL = { light: "light", dark: "dark", automatic: "system" };
	const SCHLUESSEL = ["theme", "themePreference"];

	function abgleichen() {
		const wert = WAHL[document.documentElement.getAttribute("data-theme-mode")];
		if (!wert) return;
		try {
			for (const schluessel of SCHLUESSEL) {
				if (window.localStorage.getItem(schluessel) !== wert) window.localStorage.setItem(schluessel, wert);
			}
		} catch (e) {
			// Browser ohne Speicher (privater Modus): Die Oberflächen folgen dann weiter dem Betriebssystem.
		}
	}

	abgleichen();
	new MutationObserver(abgleichen).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme-mode"] });
})();
