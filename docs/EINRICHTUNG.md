# Einrichtung einer Site

`make site` (lokal) und `bench execute tc_backoffice.einrichtung.einrichten` (Server) richten alles ein, was der Plan für den Start vorsieht. Jeder Schritt ist wiederholbar und legt nur Fehlendes an. Was nur Menschen liefern können, steht unten.

## Was die Einrichtung setzt

| Bereich | Stand nach der Einrichtung | Modul |
| --- | --- | --- |
| Firma | Träger Complete GmbH (Name änderbar in den TC Einstellungen), SKR04, EUR, Deutsch, Europe/Berlin, Geschäftsjahre | `grunddaten` |
| Konten, Artikel, Preise, Steuer | Erlöskonten 4401–4403, UE Basic/Premium/Ultra, Grundgebühr, Datenübernahme, Preisliste, 19 % | `grunddaten` |
| Rollen | eigene Rollen, Rollenprofile je Stelle (mit Insights, Learning, Urlaubs- und Auslagenfreigabe), Rechte, ausgeblendete Module. Der Vertrieb sieht Rechnungen, Zahlungen und Mahnungen nur seiner eigenen Kunden (Kundenbetreuer am Kunden, bei „Gewonnen“ der Besitzer des Deals; `eigene_kunden.py`) | `rechte` |
| Abo, Rechnung, Zahlung, Mahnung | feste Abo-Einstellungen, Pläne, Druckvorlage „TC Rechnung“ mit GiroCode, E-Rechnung, Zahlungsarten und -bedingungen, Mahnarten | `abo`, `rechnung`, `mahnung` |
| Vertrieb, Onboarding, Support | Felder im CRM und ihre Abschnitte in den Masken der CRM-Oberfläche; genau die eigenen Stufen (Lead: Neu, Nicht erreicht, Qualifiziert, Aussortiert; Deal: Termin, Demo, Vertrag, Gewonnen, Verloren), fremde Stufen werden entfernt und ihre Einträge umgezogen; Quellen, Verlustgründe und Ticketarten nur auf Deutsch; Webformular, Projektvorlagen; ohne den Einrichtungsassistenten des CRM | `vertrieb` |
| Kunde und Produkt | Knöpfe am Kunden: „Mandant öffnen“ (Adresse der Plattform in den TC Einstellungen, Vorgabe app.traeger-complete.de) und „Einladung neu senden“ an eine korrigierte Adresse, solange die Einladung offen ist | `produkt` |
| Anmeldung | Zwei-Faktor für alle (außer lokal im Entwicklermodus); Passkeys nur als zweiter Faktor, ohne Code als Ersatz, strenge Zählerprüfung, keine Ersteinrichtung nach externer Anmeldung (Auflagen aus `APPS_PRUEFUNG.md`). Passkeys werden eingeschaltet, sobald die Site eine Domain hat (`host_name`) | `apps` |
| Feiertage | Liste „Feiertage am Sitz“ (Wochenenden und gesetzliche Feiertage im Bundesland der TC Einstellungen, ab 2026 bis drei Jahre voraus), Standard der Firma und der SLA im Helpdesk | `apps` |
| Hell und Dunkel | Die Wahl am Benutzer (Desk: Hell, Dunkel, Automatisch) gilt auch für CRM, Helpdesk und Lernen. Diese Oberflächen merken sich den Wert im Browser und folgen sonst dem Betriebssystem; der Desk schreibt seine Wahl bei jedem Laden und bei jedem Wechsel in deren Schlüssel. Eine abweichende Wahl im Menü des CRM hält deshalb nur bis zum nächsten Öffnen des Desk | `public/js/farbschema.js` |
| Bundesland | wird für jede deutsche Anschrift und für den Deal aus der Postleitzahl gesetzt, niemand sucht es heraus. Zuordnung `plz_bundesland.json` (Postleitzahlen von GeoNames, geonames.org, Lizenz CC BY 4.0), neu erzeugen mit `scripts/plz_bundesland.py`. Postleitzahlen über eine Landesgrenze: Der Ort entscheidet, sonst das Land mit den meisten Orten; an der Anschrift bleibt eine Angabe von Hand stehen | `bundesland` |
| HR | Urlaubsarten Urlaub, Krankheit, Unbezahlter Urlaub; Auslagenarten mit SKR04-Konten (Vorschlag); englische Vorgaben entfernt, solange unbenutzt | `apps` |
| Anlagen | Kategorien Computer und Laptops, Server und Netzwerk (36 Monate), Büromöbel (156 Monate), GWG (Vorschlag, Konten 0650/0670) | `apps` |
| Arbeitszeit | Regel „Arbeitszeitgesetz“: höchstens 10 Stunden, 11 Stunden Ruhe, Pausen nach 6 und 9 Stunden | `apps` |
| Lohnbericht | Bericht „TC Lohnbericht“ je Monat (Stunden aus Working Time, Urlaubs-, Krankheits- und unbezahlte Tage aus Frappe HR, ohne Gründe); Versand des Vormonats als Excel-Datei an den Steuerberater am 3. des Monats, Schalter in den TC Einstellungen ab Werk aus | `lohnbericht` |
| Belege per E-Mail | Anhänge (PDF, XML, sonst Fotos) jeder Mail an das gewählte Postfach werden Belege im Status „Neu“, danach der übliche Weg mit E-Rechnung, KI, Prüfung und Freigabe. Schalter und Postfach in den TC Einstellungen, Reiter Bank und Belege, ab Werk aus | `bank_belege/mail.py` |
| PDF bei Buchung | archiviert die eigene App beim Versand (bei ZUGFeRD mit eingebetteter E-Rechnung); die App „PDF on Submit“ bleibt ohne Dokumentart, sonst läge ein zweites PDF als Original an der Rechnung | `rechnungslauf` |
| Raven | Arbeitsbereich „Träger Complete“, Kanal `backoffice-alarme` für die Alarme der eigenen App | `apps` |
| Helpdesk | interne Wissensdatenbank, kein Kundenportal, Standardart „Frage“, Beispielteams entfernt, Beispielartikel archiviert, ohne Einrichtungsassistent; nach der Anmeldung beginnt jeder auf dem Schreibtisch statt im Helpdesk | `apps` |
| Learning | kein Gastzugang, keine Selbstregistrierung, keine Stellenbörse, Kategorie „Träger Complete“, Beispielkurs und Beispielkonten entfernt | `apps` |
| Insights | Datenquelle „Backoffice“ über ein eigenes Nur-Lese-Konto (`<db_name>_insights`, nur SELECT auf Kunden, Ausgangsrechnungen und Tagesstand), Abfragen „TC Kunden“, „TC Offene Posten“, „TC Nutzung …“, Dashboards „Kennzahlen“ und „Nutzung“ | `apps` |

Das Konto der Auswertungen legt `tc_backoffice.einrichtung.apps.insights_konto` mit dem Root-Passwort von MariaDB an (`make site` tut das selbst, auf dem Server siehe `BETRIEB.md`). Die eingebaute Quelle „Site DB“ nutzt das Hauptkonto der Site und verlangt ein geprüftes TLS-Zertifikat; sie bleibt aus. TLS zur Datenbank schaltet `tc_datenbank_tls: 1` in der Site-Konfiguration ein (nur mit einem Zertifikat, dem der Container vertraut); lokal bleibt es aus.

## Was nur Menschen liefern

- Firmendaten: Name, Anschrift mit Bundesland des Sitzes, Registergericht, Steuernummer, USt-IdNr. (TC Einstellungen, Firma)
- Bank: IBAN, BIC, Gläubiger-ID, Zugang zur Bank (TC Einstellungen)
- Lohnbericht: E-Mail-Adresse des Steuerberaters und Form des Berichts bestätigen, danach Schalter einschalten (TC Einstellungen, Reiter Team)
- DATEV: Berater- und Mandantennummer vom Steuerberater (DATEV Settings je Firma); Abstimmung der vorgeschlagenen Erlös-, Aufwands- und Anlagenkonten
- Postfächer rechnungen@ und support@ mit Zugangsdaten (E-Mail-Konten); für rechnungen@ Abruf (IMAP) einschalten, dann in den TC Einstellungen „Postfach für Eingangsrechnungen“ wählen und den Schalter einschalten
- Zugänge: Produkt-Schlüssel, Documenso, Microsoft 365, sipgate, KI-Anbieter, Uptime Kuma (Geheimnisse des Containers, TC Einstellungen)
- Vorlagen vom Anwalt (Vertrag, AGB, AV-Vertrag), Grundgebühr, Konten der Personen (Leo, Simon, Gründer) mit Rollenprofil
