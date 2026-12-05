# Backoffice-Plan Träger Complete

Stand 4.12.2026 · Leo

Das Backoffice läuft ab 1.1.2027 auf Frappe mit fünfzehn Apps und einer schlanken Custom-App. Zum Jahresbeginn steht alles: die Schnittstelle zum Produkt, Abrechnung, Zahlung und Mahnung, Telefonie und Teams-Termine. Die erste Monatsrechnung geht am 2. Februar 2027 raus.

## Grundsätze

Jedes Datum hat genau ein führendes System, und jede Erweiterung liegt außerhalb des Kerns. Damit bleiben ERPNext, CRM, Helpdesk und HR mit jedem Update aktuell.

- **Lean:** Eine App kommt nur hinein, wenn ein Prozess unten sie braucht. Alles andere bleibt draußen oder ist installiert, aber ausgeblendet.
- **Updatebar:** keine Änderung am Code von Frappe, ERPNext, CRM, Helpdesk oder HR. Erweitert wird nur über die eigene App `tc_backoffice` mit Custom Fields, eigenen DocTypes, Hooks, Client Scripts und Druckvorlagen. Nur Apps mit Zweig `version-16`.
- **Ein Kunde, eine Akte:** Der ERPNext-Kunde ist führend. CRM und Helpdesk verweisen auf ihn. Seine Standorte legt der Kunde selbst im Produkt an, ERPNext übernimmt sie von dort.
- **Zuständigkeit der Systeme:**

| Daten | Führend | Andere Systeme |
| --- | --- | --- |
| Lead, Deal, Angebot | Frappe CRM (Angebot als ERPNext-Dokument) | – |
| Kunde, Abo (Vertrag, Beginn, Laufzeit, Kündigung), Preis | ERPNext | Produkt kennt nur die Kundennummer |
| Paket und Paketwechsel | Produkt (dort gilt die Wechselregel, später Selbstbedienung der Kunden) | ERPNext setzt das erste Paket und spiegelt jeden Wechsel am Abo |
| Rechnung, Zahlung, Mahnstufe | ERPNext | Produkt erhält „nur lesen“ oder „aktiv“, später auch die Rechnungen zur Anzeige |
| Mandant, Standorte, Konten, Einrichtungsstand, Support-Freigaben | Produkt (Betreiber-Plattform) | ERPNext gleicht alle fünf Minuten und beim Öffnen des Kunden ab und zeigt dort: Mandanten-ID, Zustand, Einrichtungsstand, Paket, Zahl der Mitarbeitenden, Teilnehmenden und Standorte. Support-Freigaben bleiben nur im Produkt |
| Genutzte UE je Monat | Produkt (UE-Journal, nur anfügbar) | ERPNext speichert die Monatsmeldung |
| Tickets | Helpdesk | – |
| Mitarbeitende, Urlaub, Rollen | Frappe HR | Rollenprofil steuert die Zugänge |

Gemeinsamer Schlüssel zwischen ERPNext und Produkt ist die Kundennummer aus ERPNext.

**So greifen Kunde, Abo und Paket ineinander:**

1. **Vertrag unterschrieben:** In ERPNext entstehen der Kunde und sein Abo mit Beginn und Paket. ERPNext legt daraus den Mandanten im Produkt an und gibt Kundennummer und Paket mit.
2. **Alltag:** Das Produkt schaltet nach dem Paket die Funktionen frei und zählt die UE. ERPNext kennt Vertrag und Preise und schreibt die Rechnung.
3. **Paketwechsel:** Er wird im Produkt ausgelöst, später vom Kunden selbst. Das Produkt prüft die Wechselregel und speichert das neue Paket mit Stichtag.
4. **Abgleich:** ERPNext holt alle fünf Minuten Paket, Stichtag, Zustand und Zahlen ab und schreibt sie in einen eigenen Datensatz „Mandantenstatus“, den Kunde und Abo anzeigen. Geschrieben wird nur, wenn sich etwas geändert hat, damit Nutzer beim Speichern keine Konflikte bekommen. Welche UE zu welchem Paket gehören, liefert das Produkt fertig mit der Nutzungsmeldung: bis zum Stichtag das alte Paket, danach das neue.

Alles, was Geld und Vertrag ist, liegt also in ERPNext. Nur das Paket liegt im Produkt, weil es dort die Funktionen steuert und der Kunde es dort wechselt.

## Aufbau

*(Das Schaubild „Aufbau“ ist nur im Online-Dokument zu sehen: https://claude.ai/artifact/Tur5TWuFj3iXiNqkS6y6HU)*

Die Übergabe vom Vertrieb landet direkt in ERPNext: Mit „Gewonnen“ entstehen Kunde und Abo, und die eigene App legt daraus den Mandanten im Produkt an. Bedient wird also in ERPNext. Der Mandant selbst entsteht technisch weiter im Produkt, weil dort seine Daten liegen. Die eigene App ist die einzige Brücke: Sie legt an, gibt Paketwünsche und Einschränkungen weiter und holt Zustand und UE. Die Richtung ist immer dieselbe: ERPNext ruft das Produkt auf. Das Produkt darf nach außen nur AZAV Pilot erreichen (Sperrregeln des Servers), es meldet deshalb nichts von sich aus. Website-Formulare laufen ins CRM, support@ in den Helpdesk, rechnungen@ in ERPNext.

Die Betreiber-Plattform schrumpft damit auf Pakete, KI und wenige technische Handgriffe (Leo, 4.12.2026). So verteilen sich ihre heutigen Menüpunkte:

| Menüpunkt heute | Künftig | Was dafür nötig ist |
| --- | --- | --- |
| Träger | ERPNext: Kunde anlegen (automatisch bei „Gewonnen“), einschränken und wieder freigeben, Zustand, Einrichtungsstand, Paket und Zahlen sehen. In der Plattform bleiben nur die Handgriffe an den Daten eines Trägers: Support-Zugriff mit Freigabe des Trägers, Notfallweg, Zurücksetzen, Übergabe der Daten und Löschen | Schnittstelle zum Produkt (Baustein 3) |
| Pakete | Gepflegt im Backoffice (Kachel „Träger Complete“, Maske „Pakete“: Name, Beschreibung, Zusatzfunktionen, sofort oder ab Monatserster; Leo, 5.12.2026). Stand, Versionen, Wechselregel und Wirkung bleiben im Produkt, das Backoffice überträgt über die Schnittstelle. Die Seite in der Plattform bleibt als Notweg. ERPNext setzt das erste Paket und spiegelt jeden Wechsel am Abo | Pakete und KI pflegen (`docs/PAKETE_KI.md`) |
| Nutzung | ERPNext und Insights: Die Zahlen kommen über den Abgleich, die eigene App hält je Kunde einen Tagesstand fest, das Dashboard „Nutzung“ zeigt Stand und Verlauf. Die Seite in der Plattform entfällt | Tagesstand in Baustein 3, Dashboard in Insights |
| Was ist neu? (Pflege) | ERPNext: Eintrag schreiben, veröffentlichen und zurückziehen. Die eigene App übergibt ihn ans Produkt, das ihn den Kunden wie heute anzeigt | neuer Aufruf im Produkt |
| Geplante Aktualisierung | ERPNext: Zeitfenster eintragen oder absagen. Das Produkt zeigt den Hinweis allen Trägern wie heute an | neuer Aufruf im Produkt |
| Löschprobelauf | Bleibt in der Plattform, nur für die Technik. Er zeigt an und ändert nichts | – |
| KI | Gepflegt im Backoffice: Einstellungen von Smart samt Schalter, Anweisungen mit Fassungen und Prüfstand, Smart an/aus und Modell je Träger (Leo, 5.12.2026), Schlüssel des Sprachmodells eintragen (nur schreiben, wird ans Produkt übergeben und danach im Backoffice gelöscht). Wirkung im Produkt. In der Plattform bleiben Meldungen, Rückmeldungen und Kosten je Träger | Pakete und KI pflegen (`docs/PAKETE_KI.md`) |
| Betreiberkonten | Bleibt, aber klein. Ein Konto braucht nur noch, wer Pakete, KI oder die Handgriffe an Trägerdaten bedient. Vertrieb und SDR brauchen keines mehr | Stufe „Lesen“ entfällt |

Zwei Dinge wandern bewusst nicht nach ERPNext. Der Support-Zugriff liest Daten eines Trägers und gehört deshalb hinter die eigene Anmeldung der Plattform mit Passwort und TOTP. Das Löschen läuft nur im Wartungsfenster und auf Anweisung von Simon. Deshalb fallen die Betreiberkonten nicht ganz weg, es bleiben aber nur wenige.

## Apps und Module

Alle geplanten Apps werden zum Start installiert und fertig eingerichtet: Rollen, Einstellungen und Workspaces stehen. Später kommen nur noch Inhalte dazu, etwa Lernvideos, Dashboards und Berichte. Ausgeblendet bleibt nur, was wir bewusst nicht nutzen, zum Beispiel Lohn und Lager. Ausgeblendet ist kein Schutz, die Rechte regeln die Rollen.

| App | Zum Start fertig eingerichtet | Später kommen nur Inhalte dazu | Bewusst ausgeblendet |
| --- | --- | --- | --- |
| Frappe Framework v16 | Workspaces, Berichte, Benachrichtigungen | – | – |
| ERPNext | Kunde, Artikel, Preisliste, Angebot, Ausgangsrechnung, Zahlung, Bankabgleich, Mahnung, Eingangsrechnung, Projekte, Abos (Subscription), Anlagen (Verzeichnis der Anschaffungen mit Abschreibung) | – | Lager, Fertigung, Einkauf mit Bestellungen, Qualität, das alte CRM-Modul von ERPNext (ersetzt durch Frappe CRM) |
| ERPNext Germany | Rechtliche Pflichtangaben, Steuerregeln | – | – |
| European e-Invoice | XRechnung als Standard (mit Leitweg-ID, wo vorhanden), ZUGFeRD je Kunde wählbar, Import von Eingangsrechnungen | – | – |
| ERPNext DATEV | Export an den Steuerberater (SKR04) | – | – |
| PDF on Submit | Rechnungs-PDF bei Buchung | – | – |
| Frappe CRM | Leads, Deals, Aufgaben, Notizen, Webformular | – | Telefonie-Anbindungen (Twilio, Exotel) |
| Helpdesk | Tickets aus Mail, Telefonnotiz als Ticket, SLA, interne Wissensdatenbank | – | Kundenportal (Kunden haben keinen Zugang) |
| Frappe HR | Mitarbeitende, Urlaub, Ein- und Austritt, Auslagen | – | Bewerbermanagement, Mitarbeitergespräche, Schichten, Lohn, Darlehen, Fuhrpark |
| Working Time | Arbeitszeiterfassung mit Regeln und Rollen | Einträge, sobald Angestellte da sind. Einmal im Monat gehen Stunden, Urlaub und Krankheitstage je Person als Bericht an den Steuerberater, der damit den Lohn rechnet | – |
| Learning | Lernbereich mit Rollen und Kursaufbau, Lernzugang für Kunden vorbereitet | Lernvideos | – |
| Insights | Datenquelle, Rechte, erste Kennzahlen (Kunden, offene Posten), Dashboard „Nutzung“ je Kunde | weitere Dashboards und Berichte (MRR, Kündigungen, Vertrieb) | – |
| frappe\_sipgate | Anbindung fertig eingerichtet: Anrufe am Kunden und am Ticket, Kontakte | wird eingeschaltet, sobald der Vertrag bei sipgate und die Nummern stehen | – |
| Passkeys | Anmeldung, nach Code-Prüfung | – | Ersatz: eingebaute Zwei-Faktor-Anmeldung |
| `tc_backoffice` (eigene App) | Grundeinrichtung, siehe Eigenentwicklung | Rechnungen ans Produkt übergeben (1. Quartal 2027) | – |
| Payments (Frappe) | Installiert, zum Start ohne Zahlungsanbieter | Lastschrift über GoCardless nach dem Wechsel | Stripe, PayPal und die übrigen Zahlungsanbieter |

Dazu kommt **Raven** ab Start (siehe unten).

**Raven:** interner Chat für das ganze Team (Teams nur für Kundenmeetings) und Kanal für Alarme aus der eigenen App, z. B. „Monatsmeldung fehlt“ oder „Schnittstelle gestört“. Raven hat keinen Zweig `version-16`, nur `main` und `develop`. Deshalb wird ein geprüfter Stand fest in der `apps.json` hinterlegt und jedes Update zuerst in der Testumgebung geprüft. Push-Nachrichten über Raven Cloud brauchen einen AV-Vertrag.

**Nicht installiert:** Frappe Wiki, IT Management, Stripe. Die KI-Meeting-Auswertung kommt später (Leo, 4.12.2026), dann über Teams-Transkripte und Microsoft Graph. Vexa oder Attendee bleiben eine spätere Möglichkeit für Meetings außerhalb von Teams. Das Betriebshandbuch liegt im Repository, Kundenwissen in der Wissensdatenbank des Helpdesk.

## Abrechnung

Jeder Kunde hat in ERPNext ein Abo. Das Abo ist der Vertrag und erzeugt jeden Monat die Rechnung. Am 2. Werktag ergänzt die eigene App die durchgeführten UE des Vormonats, mit einer Zeile je Standort. Diese Ergänzung ist nötig, weil ein ERPNext-Abo nur feste, ganze Mengen abrechnet.

### Preismodell

| Artikel | Einheit | Preis | Wann |
| --- | --- | --- | --- |
| UE Basic, UE Premium, UE Ultra (je ein Artikel, Namen wie im Produkt) | durchgeführte UE je Teilnehmer, mit zwei Nachkommastellen wie im Produkt | 0,20 €, 0,30 €, 0,40 € (Stand Produktvision, zu bestätigen) | monatlich nachträglich |
| Grundgebühr | Monat je Träger, einmal je Vertrag, auch bei mehreren Rechnungen | Höhe noch festzulegen, wird in ERPNext gepflegt | monatlich, ohne Nachlass im Jahresvertrag, im angebrochenen ersten und letzten Monat anteilig nach Tagen |
| Datenübernahme aus AZAV Pilot | einmalig | 1.500 € | eigene Rechnung mit Vertragsschluss, einmal und in voller Höhe (Leo, 4.12.2026), nicht im Monatslauf |

Einzelrabatte sind nicht vorgesehen: Preise kommen aus der Preisliste, der Vertrieb kann sie nicht ändern. Der einzige feste Nachlass ist der Jahresvertrag. Als Spielraum gibt es das Rabattfeld am Abo. Es ist Standard in ERPNext (Prozent oder fester Betrag) und wirkt auf die ganze Monatsrechnung, also auch auf die UE. Setzen darf es nur die Geschäftsführung. Alle Preise netto zuzüglich 19 % Umsatzsteuer.

**Jahresvertrag:** Statt des Monatsvertrags kann ein Kunde einen Jahresvertrag über zwölf Monate abschließen. Dafür bekommt er 20 % Nachlass auf den variablen Teil jeder Monatsrechnung, also auf die UE. Die Grundgebühr bleibt voll, weil sie die festen Kosten decken soll, ebenso die einmalige Datenübernahme. Abgerechnet wird weiter monatlich nach durchgeführten UE. Am Abo stehen dafür drei Felder: Laufzeit (Monat oder Jahr), Laufzeitbeginn und Laufzeitende. Bei „Jahr“ setzt die eigene App den Nachlass als Zeilenrabatt auf die Verbrauchszeilen, die Rechnung weist ihn je Zeile aus. Der Vertrieb wählt nur die Laufzeit, den Satz kann er nicht ändern. Der Satz von 20 % und die Laufzeit von zwölf Monaten stehen in den Einstellungen der eigenen App und lassen sich dort im Desk ändern. Bei Vertragsschluss wird der Satz am Abo gespeichert. Ein später geänderter Satz gilt deshalb nur für neue Verträge, nie für laufende.

Regeln im Jahresvertrag:

- **Upgrade:** jederzeit, wie im Monatsvertrag. Das höhere Paket gilt dann bis zum Laufzeitende, die Laufzeit selbst ändert sich nicht.
- **Downgrade:** bis zum Laufzeitende gesperrt, auch nach einem Upgrade in der Laufzeit. Ein Wunsch wird vorgemerkt und gilt ab dem ersten Tag nach dem Laufzeitende.
- **Kündigung:** nur zum Laufzeitende. Ob sich der Vertrag ohne Kündigung verlängert, legt der Anwalt mit dem Vertrag fest (Vorschlag: um zwölf Monate).
- **Wechsel in den Jahresvertrag:** jederzeit, die zwölf Monate beginnen am folgenden Monatsersten (Vorschlag).
- **Nachlass:** nur auf die UE. Grundgebühr und Datenübernahme stehen ohne Nachlass auf der Rechnung.

### Kunde und Standorte

- Ein Kunde in ERPNext ist ein Träger, im Sprachgebrauch des Teams eine Einrichtung. Seine Standorte legt der Kunde selbst im Produkt an, jeder mit eigener Standortleitung. ERPNext übernimmt die Standorte beim Abgleich aus dem Produkt und pflegt sie nicht selbst.
- Die Rechnung geht an den Träger und zeigt eine Zeile je Standort und Paket. Soll ein Standort oder ein Tochterunternehmen eine eigene Rechnung bekommen, wird dafür ein eigener Kunde in ERPNext angelegt und mit dem Hauptkunden verknüpft. Er hat eine eigene Anschrift, eine eigene Debitorennummer, einen eigenen Zahlungsweg und eine eigene Mahnung. Ihm werden seine Standorte zugeordnet.
- Beide Formate sind eingerichtet (Leo, 4.12.2026). Standard ist XRechnung: öffentliche Träger mit ihrer Leitweg-ID, alle anderen mit der Kundennummer als Käuferreferenz. Eine XRechnung ist eine reine Datendatei. Deshalb liegt jeder Mail das Rechnungs-PDF als lesbare Ansicht bei, der Kunde braucht kein eigenes Anzeigeprogramm. Wer nur ZUGFeRD verarbeiten kann, bekommt ZUGFeRD: ein PDF, in dem die Rechnungsdaten eingebettet sind. Welches Format ein Kunde bekommt, steht als Feld am Kunden.

**Bundesland:** Niemand sucht es heraus: Es wird aus der Postleitzahl gesetzt (Entscheidung 6.12.2026, abweichend vom ersten Plan mit Pflichtfeld in der Anschrift). An der Anschrift des Kunden steht es im Standardfeld, am Deal in einem eigenen Feld zur Auswertung, das in keiner Eingabemaske vorkommt. Rechnungen gehen trotzdem für alle Kunden am selben Tag raus: Der 2. Werktag richtet sich nach dem Feiertagskalender an unserem Sitz (von Leo bestätigt, das Bundesland kommt mit der Firmenanschrift in die Einstellungen), und eine Rechnung, die an einem Feiertag des Kunden ankommt, schadet nicht, weil die Zahlungsfrist 14 Tage läuft. Genutzt wird das Bundesland für Mahnanrufe und Einschränkungen, die nie auf einen Feiertag des Kunden fallen, und für Auswertungen im Vertrieb.

### Abo in ERPNext

Jeder Träger hat ein Haupt-Abo. Nur dort hängt die Grundgebühr, sie fällt also je Träger genau einmal im Monat an. Ein Standort oder Tochterunternehmen mit eigener Rechnung bekommt ein eigenes Abo ohne Grundgebühr, auf dieser Rechnung stehen nur die eigenen UE. Paket und Laufzeit bestimmt allein der Träger am Haupt-Abo (Leo, 4.12.2026). Jedes weitere Abo übernimmt beides von dort und lässt sich darin nicht ändern. Ein Paketwechsel gilt deshalb immer für den ganzen Träger, mit allen Standorten und Tochterunternehmen. Im Produkt ist das ohnehin so, weil das Paket am Mandanten hängt. Bekommt der Träger selbst keine Rechnung, steht die Grundgebühr bei dem Rechnungsempfänger, der im Vertrag benannt wird. Die Abo-Liste mit Filter nach Status und Paket ist die Übersicht über alle Kunden, auch bei 600 bis 1000.

| Aufgabe | ERPNext-Abo (Standard) | Ergänzung der eigenen App |
| --- | --- | --- |
| Vertrag: Beginn, Ende, Status | ja | steuert die Kündigung über das Enddatum, der Standard-Knopf zum Kündigen ist gesperrt |
| Monatsrechnung je Kalendermonat | ja, automatisch als Entwurf zum Monatsende | setzt das Rechnungsdatum auf den 2. Werktag, bucht und versendet nach bestandener Prüfung |
| Grundgebühr | ja, als fester Plan mit Menge 1, nur am Haupt-Abo des Trägers | – |
| Verbrauch je UE | nein, ein Plan kennt nur eine feste ganze Menge | hängt die Verbrauchszeilen aus der Nutzungsmeldung an den Entwurf |
| Paket | nein | Feld „Paket“ am Abo, gespiegelt aus dem Produkt |
| Zahlungsverzug | Status „Unbezahlt“. Neue Rechnungen laufen nur weiter, wenn die Einstellung dafür an ist (siehe unten) | Einschränkungsvorschlag an die Geschäftsführung |
| Kennzahlen (MRR, Kündigungen) | Berichte über Abos und Rechnungen | Dashboards in Insights |
| Rabatt | ja, Prozent oder fester Betrag je Abo, wirkt auf den Nettobetrag der ganzen Rechnung | keine. Das Feld wird nur für die Geschäftsführung freigegeben |
| Jahresvertrag | nein. Das Enddatum des Abos bleibt im Jahresvertrag leer | Felder Laufzeit, Laufzeitbeginn und Laufzeitende. Speichert den Nachlasssatz bei Vertragsschluss am Abo und setzt ihn als Zeilenrabatt auf die UE, gibt das Laufzeitende ans Produkt weiter, lässt Downgrade und Kündigung erst zum Laufzeitende zu |

Ein Abo braucht mindestens einen Plan. Am Haupt-Abo ist das die Grundgebühr. Ihre Höhe steht im Plan und lässt sich in ERPNext ändern. Bei einem Abo ohne Grundgebühr dient ein Plan mit 0 € als Platzhalter. Er erzeugt eine Zeile über 0 €, die die eigene App vor dem Buchen entfernt.

**Feste Einstellungen des Abo-Moduls:** Der Standard von ERPNext passt an sechs Stellen nicht. Die eigene App setzt diese Einstellungen selbst und sichert jede mit einem Test ab. Geprüft am Code des Zweigs version-16 am 4.12.2026, nach Hinweisen eines zweiten Panels, noch nicht im laufenden System.

- **Neue Rechnung trotz offener Rechnung: an.** Im Standard ist das aus. Dann wird ein Monat nie berechnet, sobald eine frühere Rechnung offen ist.
- **Anteilige Berechnung: aus.** Im Standard ist sie an. Dann hinge die Grundgebühr vom Tag des Laufs ab. Beginnt oder endet ein Vertrag mitten im Monat, rechnet stattdessen die eigene App die Grundgebühr anteilig nach Tagen: Vertragstage geteilt durch die Tage des Monats, auf den Cent gerundet (Leo, 4.12.2026).
- **Rechnungen automatisch buchen: aus.** Im Standard ist das an. Gebucht wird erst, wenn die Verbrauchszeilen an der Rechnung hängen.
- **Rabatt auf den Nettobetrag.** Im Standard rechnet der Rabatt am Abo auf den Bruttobetrag.
- **Das Abo beginnt technisch am Monatsersten.** Der wirkliche Vertragsbeginn steht in einem eigenen Feld. So bleiben die Zeiträume Kalendermonate, ohne die Standardoption, die auch im Monatsvertrag ein Enddatum erzwingt.
- **Kündigung nur über die eigene App.** Sie setzt das Enddatum, und nur bei einer echten Kündigung. Das Laufzeitende des Jahresvertrags steht in einem eigenen Feld. Mit einem Enddatum hört das Abo auf zu rechnen, und nach einer Verlängerung begännen die Zeiträume am Tag der Änderung statt am Monatsersten. Bei einer Kündigung zum 15. setzt die App auch das Ende des letzten Abrechnungszeitraums auf den 15. und rechnet die Grundgebühr anteilig, sonst stünde der volle Monat auf der Rechnung. Der Standard-Knopf ist gesperrt, weil er sofort eine Rechnung erzeugt und „zum Periodenende“ nur das Ende des Abrechnungsmonats meint.

Nach Zahlungsverzug wird ein Abo nie automatisch gekündigt, diese Einstellung bleibt aus.

### Monatslauf

1. **Monatsende:** ERPNext erzeugt aus jedem Abo einen Rechnungsentwurf für den abgelaufenen Monat, mit Zeitraum und Grundgebühr.
2. **Nutzung holen:** Die eigene App holt je Mandant die UE-Summen des Vormonats aus dem Produkt, je Standort und Paket, und speichert sie als DocType „Nutzungsmeldung“. Nachträge und Stornos für frühere Monate kommen getrennt mit. Das Produkt liefert die UE fertig dem Paket zugeordnet, auch bei einem Paketwechsel mitten im Monat. ERPNext rechnet das nicht selbst nach. Mandant plus Monat ist eindeutig, eine zweite Meldung wird abgewiesen.
3. **2. Werktag:** Die eigene App hängt die Verbrauchszeilen an den Entwurf (eine Zeile je Standort und Paket), im Jahresvertrag mit Nachlass, entfernt die Platzhalterzeile über 0 € und setzt das Rechnungsdatum. Die Datenübernahme läuft nicht im Monatslauf, sie bekommt mit Vertragsschluss eine eigene Rechnung.
4. **Automatische Prüfung:** Jede Rechnung durchläuft feste Regeln: Meldung vorhanden, Summe der Meldung gleich Summe der Rechnung, Preise gleich der Preisliste, keine zweite Rechnung für denselben Zeitraum, Betrag nicht negativ und unter einer festen Obergrenze, E-Rechnungsdatei besteht die Formatprüfung. Die Abweichung zum Vormonat (höchstens 30 %) wird erst ab dem dritten Monat eines Kunden geprüft, vorher schlüge sie immer an.
5. **Buchen und Versand:** Rechnungen ohne Auffälligkeit werden automatisch gebucht und als XRechnung mit PDF (oder als ZUGFeRD, je nach Kunde) von rechnungen@traeger-complete.de an die Rechnungsadresse geschickt. Die E-Rechnungsdatei wird zusammen mit dem PDF an der Rechnung archiviert, denn sie ist das Original. Bei Kunden mit Mandat kündigt die Rechnung den Einzug an, er folgt frühestens zwei Kalendertage später. Später sind die Rechnungen zusätzlich im Produkt abrufbar.
6. **Ausnahmen:** Auffällige Rechnungen bleiben Entwurf, stehen in einer Liste und werden in Raven gemeldet. Leo oder Simon geben sie frei oder korrigieren.
7. **Nachträge:** UE, die nach dem Monatsende gebucht oder storniert werden, zählen im Folgemonat. Auf der Rechnung des Folgemonats stehen sie als eigene Zeilen mit dem Monat, zu dem sie gehören, zum Beispiel „Nachtrag UE aus Januar“ oder „Storno UE aus Januar“. Jede dieser Zeilen nennt den Leistungsmonat und die Nummer der ursprünglichen Rechnung. Übersteigen die Stornos die Monatsrechnung, entsteht eine Gutschrift statt einer negativen Rechnung. Eine gebuchte Rechnung wird nie geändert.

Im ersten Abrechnungsmonat bleibt der automatische Versand ausgeschaltet (ein Schalter in den Einstellungen), damit jede Rechnung einmal angesehen wird. Danach läuft der Monatslauf ohne Handarbeit. Jeder Schritt merkt sich je Abo und Monat, ob er erledigt ist. Bricht der Lauf ab, setzt ein neuer Start dort fort und erzeugt nichts doppelt. Eine Rechnung über 0 € wird nicht verschickt (Vorschlag).

Geld wird Cent-genau getestet: Rundung je Zeile, Summe der Meldung gleich Summe der Rechnung.

**Zählregel (von Leo bestätigt am 4.12.2026):** Gezählt werden die Einträge im UE-Journal des Produkts nach dem Zeitpunkt ihrer Erfassung, Buchungen minus Stornos. Das Journal wird nur fortgeschrieben, eine Monatssumme ändert sich deshalb nachträglich nicht. So braucht die Rechnung am 2. Werktag keinen Monatsabschluss des Trägers. Nicht gezählt werden UE, die aus AZAV Pilot übernommen wurden, und Testträger. Entschieden am 5.12.2026: UE aus Kursen zählen wie UE aus dem Coaching, und UE, die der Träger als „nicht abrechenbar“ markiert hat, zählen nicht.

### Zahlung und Mahnung

- **Zahlungswege zum Start:** Überweisung (Standard) und SEPA-Lastschrift für Kunden mit Mandat. Jede Rechnung ohne Lastschrift trägt im PDF einen GiroCode mit Empfänger, IBAN, Betrag und Rechnungsnummer. Rechnungen mit Lastschrift tragen stattdessen den Hinweis, dass und wann der Betrag eingezogen wird. Karte und Vorkasse später.
- **Lastschrift über Revolut:** Zum Start bleibt alles bei Revolut (Leo, 4.12.2026). Eingezogen wird über die Merchant API von Revolut als SEPA-Basislastschrift mit eigener Gläubiger-ID ([Beschreibung](https://developer.revolut.com/docs/guides/merchant/accept-payments/online-payments/sepa-direct-debit/introduction)). Eine fertige Anbindung für Frappe gibt es dafür nicht, die eigene App baut sie. GoCardless ist zurückgestellt und kommt erst, wenn es sich rechnet (siehe unten).
- **Ablauf:** Nach der Unterschrift bekommt der Kunde einen Link auf eine kleine Seite der eigenen App. Dort gibt er im Fenster von Revolut seine IBAN ein und erteilt das Mandat. Revolut vergibt die Mandatsreferenz, die eigene App speichert das Mandat am Kunden und schickt die Bestätigung. Jede Rechnung nennt Betrag, Einzugstag, Mandatsreferenz und Gläubiger-ID und gilt damit als Ankündigung. Frühestens zwei Kalendertage später löst die eigene App den Einzug aus (Vorschlag: fünf Tage nach dem Versand). Meldet Revolut den Eingang, bucht ERPNext die Zahlung. Ohne Mandat bleibt die Rechnung offen und wartet auf die Überweisung.
- **Was wir selbst erledigen:** Revolut speichert keine Mandate und verschickt weder die Bestätigung noch die Ankündigung. Die eigene App führt deshalb das Mandatsverzeichnis (Aufbewahrung bis mindestens 14 Monate nach dem letzten Einzug), verschickt beides und nimmt die Meldungen von Revolut an. Schlägt ein Einzug fehl oder holt der Kunde das Geld zurück, öffnet sie die Rechnung wieder und meldet es in Raven.
- **Kosten:** Im Tarif Grow 0,6 % (höchstens 5 €) plus 0,20 € je Einzug und 15 € je Rückgabe durch den Kunden, ohne Freikontingent ([Preisliste Revolut Business Grow](https://cdn.revolut.com/terms_and_conditions/pdf/business_fees_grow_6cf74789_2.9.1_1784299877_en.pdf), gültig ab 22.9.2026, gelesen am 4.12.2026). Das Geld landet auf dem Händlerkonto bei Revolut, nach Angabe von Revolut binnen eines bis fünf Bankarbeitstagen.
- **Überweisungen:** Die eigene App holt die Kontoumsätze über die Revolut-API, der Bankabgleich ordnet sie über die Rechnungsnummer zu. Solange das Revolut-Konto noch nicht besteht, lässt sich ein Kontoauszug als Datei einlesen. Eingehende Euro-Überweisungen kosten im Tarif Revolut Business Grow nichts.
- **Mahnung:** ERPNext-Mahnwesen mit drei Stufen. Nach der 2. Mahnung und einem Anruf schlägt das System den Nur-Lese-Zugang vor, entscheiden tut ein Mensch. Eine volle Sperre gibt es dabei nicht. Eine eingezogene Lastschrift kann der Kunde acht Wochen lang zurückgeben. Dann ist die Rechnung wieder offen, und es gilt sofort die Mahnstufe von vorher (Vorschlag).

**Vor dem Bau mit Revolut zu klären:** Erstens, ob ein Mandat Einzüge deckt, deren Betrag jeden Monat anders ist. Die Beschreibung verlangt ein neues Mandat, sobald sich Betrag oder Termin im Mandat ändern. Zweitens, ob das Mandat ohne eine erste Zahlung erteilt werden kann. Drittens, wie die Lastschrift im Tarif Grow freigeschaltet wird. Viertens, welcher Name auf dem Kontoauszug des Kunden steht. Nötig ist außerdem eine Gläubiger-ID der Deutschen Bundesbank. Einen Testzugang gibt es für die Lastschrift bei Revolut nicht. Gebaut wird deshalb nach der Beschreibung, geprüft erst mit dem echten Konto nach der Firmengründung.

**Wann sich der Wechsel zu GoCardless lohnt:** Gebühren je Einzug im Vergleich.

| Eingezogener Betrag | Revolut | GoCardless | Günstiger |
| --- | --- | --- | --- |
| 50 € | 0,50 € | 0,70 € | Revolut um 0,20 € |
| 80 € | 0,68 € | 1,00 € | Revolut um 0,32 € |
| 133 € | 1,00 € | 1,00 € | gleich |
| 300 € | 2,00 € | 1,00 € | GoCardless um 1,00 € |
| 500 € | 3,20 € | 1,00 € | GoCardless um 2,20 € |
| ab 833 € | 5,20 € | 1,00 € | GoCardless um 4,20 € |

GoCardless kostet 1 % plus 0,20 €, höchstens 1,00 € je Einzug, und 5 € je fehlgeschlagenem Einzug ([Preisliste GoCardless](https://gocardless.com/de-de/preise/), Stand 4.12.2026). **Auf dem Kontoauszug des Kunden steht im Standardtarif GoCardless, der eigene Name kostet 50 € im Monat.** (großer Nachteil) Deshalb ist GoCardless zurückgestellt (Leo, 4.12.2026). Der Wechsel lohnt, sobald die Ersparnis je Einzug die 50 € im Monat deckt: bei Rechnungen um 300 € ab rund 50 Kunden mit Lastschrift, bei 500 € ab rund 23, ab 833 € ab rund 12. Unter 133 € je Rechnung lohnt er nie. ERPNext weist die Lastschriftgebühren je Monat aus, damit der Zeitpunkt sichtbar wird. Die App Payments mit der Anbindung an GoCardless ist dafür schon installiert. Ob die Mandate beim Wechsel mitgenommen werden können oder neu erteilt werden müssen, ist dann zu prüfen.

### Buchhaltung

- **Kontenrahmen SKR04:** Die Firma wird in ERPNext mit der Kontenplan-Vorlage SKR04 angelegt, der DATEV-Export läuft mit SKR04. Der Kontenrahmen lässt sich nach den ersten Buchungen praktisch nicht mehr wechseln, er muss also beim Anlegen stimmen.
- **Konten (Vorschlag, mit dem Steuerberater abstimmen):** je Artikel ein Erlöskonto, damit Nutzung, Grundgebühr und Datenübernahme getrennt auswertbar sind. Forderungen und Bank sind die SKR04-Standardkonten, Kunden bekommen Debitorennummern für DATEV.
- **Abschluss:** monatlicher DATEV-Export an den Steuerberater, Belege der Eingangsrechnungen hängen an der Buchung. Anlagen: Laptops, Server und andere größere Anschaffungen stehen im Anlagenverzeichnis von ERPNext, mit Kategorie, Nutzungsdauer und der Person, die das Gerät hat. Ob ERPNext die Abschreibung bucht oder der Steuerberater sie in DATEV führt, legt der Steuerberater fest, damit sie nicht doppelt gebucht wird.

### Eingangsrechnungen, Belege und Bank

Eingangsrechnungen und Belege landen fertig vorbereitet als Entwurf in ERPNext. Ein Mensch gibt nur noch frei. Die KI bucht nie selbst und löst nie eine Zahlung aus.

1. **Eingang:** Rechnungen von Lieferanten kommen an rechnungen@traeger-complete.de oder werden im Desk hochgeladen. Belege zu Kartenzahlungen fotografiert man in der Revolut-App, die eigene App holt sie von dort ab.
2. **E-Rechnungen ohne KI:** Kommt eine XRechnung oder ZUGFeRD-Rechnung, liest die App European e-Invoice die Daten direkt und exakt aus. Beide Formate müssen sich einlesen lassen (Leo, 4.12.2026), das wird in der Testumgebung mit je einer Beispielrechnung geprüft.
3. **PDF und Foto mit KI:** Alles andere liest Claude Haiku aus und liefert feste Felder: Lieferant, Rechnungsnummer, Datum, Positionen, Netto, Steuer, Brutto, IBAN, Fälligkeit.
4. **Prüfung durch das System:** Summen müssen aufgehen, die Rechnungsnummer darf beim Lieferanten nicht doppelt sein, der Lieferant wird über USt-ID oder IBAN zugeordnet. Das Aufwandskonto wird aus der letzten Buchung des Lieferanten vorgeschlagen. Unsichere Felder sind markiert.
5. **Freigabe:** Die Buchhaltung sieht Entwurf und Original nebeneinander, korrigiert bei Bedarf und bucht. Bezahlt wird im Zahlungslauf mit zwei Personen.
6. **Bank:** Die eigene App holt die Kontoumsätze von Revolut über die API. Der Bankabgleich ordnet Zahlungseingänge über die Rechnungsnummer zu und verknüpft Kartenzahlungen mit ihrem Beleg.

**KI-Anbindung:** Claude Haiku 5.5 über einen Anbieter, der in der EU verarbeitet (Google Cloud oder Amazon Bedrock mit EU-Region), mit AV-Vertrag. Die direkte Claude-API bietet heute nur die Wahl zwischen weltweit und USA. Ein Beleg kostet deutlich unter einem Cent. In den Belegen stehen Geschäftsdaten von Lieferanten, keine Daten von Teilnehmenden.

## Prozesse

Acht Prozesse decken den Weg vom ersten Kontakt bis zur Kündigung ab, dazu Ein- und Austritt im Team. Jede Übergabe hat Pflichtfelder: Fehlen sie, lässt sich der Status nicht weiterschalten.

### 1. Vertrieb: Lead bis Vertrag

| Stufe | Wer | Pflichtfelder | System tut |
| --- | --- | --- | --- |
| Lead | SDR | Träger, Ansprechpartner mit Funktion, Quelle, Einwilligung E-Mail, Zahl der Standorte | Webformular legt Lead an, Dublettenprüfung, Zuweisung reihum |
| Qualifiziert | SDR | ungefähre Teilnehmerzahl, heutige Software (AZAV Pilot ja/nein), Entscheider, Zeitrahmen | Wiedervorlage bei „nicht erreicht“ |
| Termin | SDR → Gründer (AE) | Termin, Teams oder vor Ort, Erwartung des Kunden | Der SDR bucht den Termin direkt im Kalender des AE: freie Zeiten aus Outlook, Einladung mit Teams-Link oder Adresse vor Ort an den Kunden. Lead wird Deal, Aufgabe „Vorbereitung“ |
| Demo | AE | Einwände, Wettbewerber, Entscheidungsweg, nächster Schritt mit Datum | Aufgabe „Nachfassen“. Später: KI-Zusammenfassung aus dem Transkript am Deal und Entwurf der Nachfass-Mail zur Freigabe |
| (Angebot) | AE | Keine eigene Stufe mehr (Vorgabe 5.12.2026: kürzere Pipeline, nach der Demo folgt der Vertrag). | Nur auf Wunsch des Kunden: Angebot als ERPNext-Dokument aus dem Deal, Preise aus der Preisliste, Spanne niedrig / erwartet / hoch aus dem Preisrechner, beim Jahresvertrag mit Nachlass |
| Vertrag | AE | Paket, Laufzeit (Monat oder Jahr), Rechnungsempfänger zentral oder je Standort, Datenübernahme ja/nein, Unterzeichner mit Name, Funktion und E-Mail, Vertretungsbefugnis geprüft, Person für die Einrichtung mit Name und E-Mail (vorbelegt mit dem Unterzeichner), Startdatum, Zahlungsweg (Überweisung oder Lastschrift), Kurzname, Weg (leer oder AZAV Pilot) | Die eigene App baut aus den Vorlagen das Vertragspaket in Documenso (Vertrag mit AGB, AV-Vertrag) und schickt die Mail zur Unterschrift. Erinnerung nach 3 und 7 Tagen |
| Gewonnen / Verloren | System / AE | bei Verlust: Grund aus Liste, Wiedervorlagedatum | Unterschrieben: Documenso meldet es, das PDF mit Signaturprotokoll hängt am Kunden, der Deal wird „Gewonnen“, Kunde, Abo und Mandant entstehen. Bei Zahlungsweg Lastschrift geht der Link zur Mandatsseite raus. Verloren: Aufgabe zum Datum |

Stufen im CRM (Vorgabe 5.12.2026, nur diese, alle deutsch): Lead „Neu“, „Nicht erreicht“, „Qualifiziert“, „Aussortiert“ (mit Grund); Deal „Termin“, „Demo“, „Vertrag“, „Gewonnen“, „Verloren“. Die englischen Standardstufen von Frappe CRM gibt es nicht mehr, eine fremde Stufe weist die eigene App ab.

Regel: kein Deal ohne nächsten Schritt mit Datum. Der Preisrechner im Deal (Teilnehmer × UE je Monat × Preis) besteht aus vier Feldern und einem Client Script.

**Unterschrift und Rechtliches:**

- **Unterschrift:** elektronisch über Documenso, selbst gehostet auf sign.traeger-complete.de. Jedes Dokument wird mit eigenem Zertifikat versiegelt und bekommt ein Protokoll (wer, wann, welche E-Mail-Adresse). Für den Software-Vertrag und den AV-Vertrag schreibt das Gesetz keine Unterschrift auf Papier vor. Das bestätigt der Anwalt zusammen mit den Vorlagen.
- **Vertretungsbefugnis:** Der AE trägt den Unterzeichner mit Funktion ein und gleicht ihn bei GmbH, gGmbH und Verein mit dem Register ab (Haken im Deal). Ohne Haken geht kein Vertrag raus. Im Dokument bestätigt der Unterzeichner, dass er den Träger vertreten darf.
- **Lastschrift:** Der Kunde wählt den Zahlungsweg im Vertrag. Bei Lastschrift bekommt er nach der Unterschrift automatisch den Link, über den er das SEPA-Mandat online erteilt (Fenster von Revolut auf einer Seite der eigenen App). Mandatsreferenz und Status stehen danach am Kunden. Die Bestätigung des Mandats und die Ankündigung jedes Einzugs verschicken wir selbst, die Ankündigung steht auf der Rechnung.
- **Vorlagen:** Vertrag, AGB und AV-Vertrag mit den technischen und organisatorischen Maßnahmen setzt ein Anwalt auf, sie liegen mit Fassungsnummer in Documenso. Am Kunden steht, welche Fassung er unterschrieben hat.
- **Ablage:** Das unterschriebene PDF liegt am Kunden in ERPNext und in der Sicherung und wird nach den gesetzlichen Fristen aufbewahrt.

### 2. Onboarding

Mit „Gewonnen“ entstehen das Abo und ein Projekt aus der Vorlage. Die eigene App legt den Mandanten im Produkt an und übergibt Kurzname, Paket, Weg und die Person für die Einrichtung mit E-Mail-Adresse. Sie bekommt im Produkt das erste Konto der Geschäftsführung und die Einrichtungsmail mit dem Link. Die Adresse stammt aus dem unterschriebenen Vertrag. Für einen Tippfehler braucht es einen Korrekturweg: Solange die Einladung nicht angenommen ist, lässt sie sich zurückziehen und an die richtige Adresse neu senden. Ob das Produkt das schon kann, wird mit dem Aufruf „Mandant anlegen“ geprüft und sonst ergänzt. Diese Angaben sind deshalb Pflichtfelder am Vertrag. Pflicht ist ab der Stufe „Vertrag“ auch die Anschrift des Trägers (Straße und Hausnummer, PLZ, Ort; Entscheidung 5.12.2026): Sie geht mit an das Produkt und wird die Rechnungsanschrift des Kunden, ohne sie besteht die E-Rechnung die Formatprüfung nicht. Das Produkt kennt beide Wege schon heute:

|  | Start leer | Datenübernahme aus AZAV Pilot |
| --- | --- | --- |
| Weg im Produkt | „Manuell“ | „AZAV Pilot“ mit eingebautem Import und Übernahmebuch |
| Mandant | wird automatisch angelegt, das Produkt schickt die Einladung an die GF sofort | wird automatisch angelegt. Leo oder Simon richten über „Selbst einrichten“ ein, die GF bekommt ihren Zugang nach der Übernahme |
| Aufgaben | Einrichtungsstrecke begleiten, Schulung, erste UE erfasst | Zugang zu AZAV Pilot vom Kunden, Import, Abgleich im Übernahmebuch, Freigabe durch den Kunden, Schulung |
| Wer | Leo oder Simon | Leo oder Simon (zunächst von Hand) |
| Rechnung | ab dem ersten Monat mit UE | 1.500 € mit Vertragsschluss, Nutzung ab dem ersten Monat mit UE. Übernommene UE werden nicht berechnet |

**Go-live** ist erreicht, wenn die Einrichtungsstrecke im Produkt abgeschlossen ist, geschult wurde und die erste echte UE erfasst ist. Den Einrichtungsstand zeigt ERPNext aus dem laufenden Abgleich. Dann wird das Projekt geschlossen und offene Punkte werden Tickets. Vor dem ersten externen Kunden muss der Mailversand des Produkts auf Echtversand stehen: Bis 1.1.2027 gehen Mails nur an die sechs Pilotnutzer.

### 3. Support

- Kunden haben keinen Zugang zum Backoffice, ein Kundenportal gibt es nicht. Anfragen kommen aus dem Produkt oder per Mail an support@. Beides wird ein Ticket im Helpdesk, die Antwort geht per Mail an den Absender.
- Aus dem Produkt: ein Hilfe-Formular, das die Anfrage mit Träger und Absender an support@ schickt. Das ist eine kleine Arbeit im Produkt, Mails versendet es schon heute.
- Anrufe laufen über sipgate: Beim Klingeln zeigt das Backoffice den Kunden, der Anruf steht danach am Kunden und wird mit einem Klick ein Ticket. Leo oder Simon nehmen an.
- Ticketarten: Frage, Fehler, Rechnung, Wunsch. „Fehler“ bekommt Mandant, Schritte und erwartetes Ergebnis, nie Daten von Teilnehmenden.
- Zugriff auf Daten im Produkt nur über die befristete Freigabe des Trägers, wie heute.
- Antworten, die sich wiederholen, werden Textbausteine und interne Artikel im Helpdesk. Lernvideos für Kunden kommen Anfang Q3 2027 in Learning. Kunden bekommen dafür einen eigenen Lernzugang nur für Learning, ohne Tickets und Rechnungen, aus dem Produkt verlinkt.

### 4. Monatsabrechnung

Wie unter Abrechnung beschrieben: Entwurf aus dem Abo, Nutzung holen, Verbrauchszeilen am 2. Werktag, automatische Prüfung, Buchung und Versand ohne Handarbeit. Nur Ausnahmen landen in einer Liste.

### 5. Mahnung und Nur-Lese-Zugang

1. Rechnung fällig nach 14 Tagen.
2. Zahlungserinnerung, danach 1. und 2. Mahnung im Abstand von je 14 Tagen.
3. Nach der 2. Mahnung: Anruf beim Kunden, Ankündigung der Einschränkung.
4. Einschränkung nur mit Freigabe eines Gründers: erst Nur-Lese-Zugang mit Datenexport, nie sofortige Sperre. Jede Einschränkung wird mit ihrem Grund gespeichert: Zahlungsverzug oder Vertragsende. Nach Zahlungseingang hebt das System nur eine Einschränkung wegen Zahlungsverzug automatisch auf. Wer nach dem Vertragsende nur noch lesen darf, bleibt dabei, auch wenn eine Zahlung eingeht.

Den Nur-Lese-Zugang gibt es im Produkt heute noch nicht: Ein Träger ist aktiv, gesperrt oder Testträger. Er wird im Dezember 2026 zusammen mit der Schnittstelle gebaut. Der Träger kann dann alles lesen und exportieren, aber nichts mehr bearbeiten.

### 6. Paketwechsel

Ein **Upgrade** geht jederzeit und gilt ab dem Tag der Umstellung. Ein **Downgrade** läuft wie eine Kündigungsfrist: mindestens ein Monat ab Eingang des Wunsches, wirksam zur Monatsmitte (15.) oder zum Monatsende. Das kleinere Paket gilt ab dem Folgetag, also ab dem 16. oder ab dem 1.

| Wunsch geht ein am | Höheres Paket gilt bis | Kleineres Paket gilt ab |
| --- | --- | --- |
| 10. März | 15. April | 16. April |
| 15. März | 15. April | 16. April |
| 20. März | 30. April | 1. Mai |

**Im Jahresvertrag:** Das Upgrade läuft wie oben. Ein Downgrade ist bis zum Laufzeitende gesperrt, auch wenn der Kunde in der Laufzeit schon ein Upgrade gemacht hat. Die eigene App gibt das Laufzeitende ans Produkt weiter, die Wechselregel dort lehnt ein früheres Downgrade ab. Das höhere Paket gilt nach einem Upgrade bis zum Laufzeitende.

Kunden sollen den Wechsel später selbst im Produkt auslösen (Geschäftsführung des Trägers, in den Einstellungen). Deshalb wird die Regel im Produkt umgesetzt, so gibt es sie nur an einer Stelle. Bis die Selbstbedienung steht, erfasst der Support den Wunsch am Abo in ERPNext, und die eigene App gibt ihn ans Produkt weiter. In beiden Fällen holt ERPNext Paket und Stichtag aus dem Produkt und trägt sie am Abo ein. Die Monatsrechnung bewertet jede UE mit dem Paket, das am Tag der UE galt. Heute kennt das Produkt Paketwechsel mit Stichtag, aber weder den Unterschied zwischen Upgrade und Downgrade noch eine Frist.

### 7. Kündigung

Eine Kündigung in Textform wird ein Ticket „Kündigung“ mit Grund aus der Liste. Im Monatsvertrag gilt die Frist wie beim Downgrade: mindestens ein Monat, wirksam zur Monatsmitte oder zum Monatsende. Am Abo wird das Vertragsende gesetzt, ERPNext erzeugt die Schlussrechnung. Das trägt ein Mensch in der eigenen App in ERPNext ein, im Produkt selbst kann ein Kunde nicht kündigen. Gebaut ist davon heute noch nichts: Die eigene App entsteht im Dezember 2026 (Baustein 4), und das Produkt bekommt den Nur-Lese-Zustand bis 31.12.2026. Zum Vertragsende bekommt der Träger den Nur-Lese-Zugang, und die Übergabe der Daten wird im Produkt festgehalten (Export oder Verzicht, mit Nachweis).

Im Jahresvertrag wirkt die Kündigung zum Laufzeitende, das am Abo steht. Bis dahin laufen Rechnungen und Nachlass weiter.

Das Löschen bleibt ein Handgriff in der Plattform und wird nie aus Frappe ausgelöst. Es sperrt heute kurz alle Träger und läuft deshalb nur im angekündigten Wartungsfenster, nach einer Sicherung, auf Anweisung von Simon und mit zwei Personen. Für große Träger ist das noch offen (K-235). Die Löschbestätigung an die Geschäftsführung schickt der Support von Hand.

### 8. Team: Ein- und Austritt

|  | Eintritt | Austritt |
| --- | --- | --- |
| Auslöser | Mitarbeiter in Frappe HR angelegt, 5 Werktage vor Start | Austrittsdatum in Frappe HR |
| Automatisch | Frappe-Konto mit Rollenprofil der Stelle, Checkliste für alle Zugänge | Frappe-Konto am Stichtag deaktiviert, Checkliste |
| Von Hand (Checkliste) | M365, sipgate, Betreiberkonto im Produkt (legt die Technik per Skript auf dem Server an), 1Password, Revolut-Karte, GitHub, Hetzner je nach Rolle | dieselben Zugänge sperren, geteilte Passwörter binnen 24 Stunden wechseln, Deals und Tickets neu zuweisen |
| Verantwortlich | Gründer, der einstellt; IT (Leo oder Simon) | Gründer; IT |

## Rollen und Rechte

Jede Person hat ein Rollenprofil in Frappe. Die Betreiber-Plattform behält ihre eigene Anmeldung und bekommt eigene Stufen. Welche Stufe jemand dort erhält, legt das Rollenprofil fest und steht in der Checkliste beim Eintritt. Gesperrt ist alles, was nicht ausdrücklich erlaubt ist. Kunden haben keine Rolle und keinen Zugang in Frappe.

### Rollen in Frappe

| Rolle | Wer heute | Darf | Darf nicht |
| --- | --- | --- | --- |
| Technik und Betrieb | Leo, Simon | System Manager (eigenes Admin-Konto, getrennt vom Alltagskonto), Custom-App, Schnittstellen, Plattform voll | – |
| Onboarding und Support | Leo, Simon | Kunden, Kontakte, Projekte, Tickets voll; Vertrag, Paket, Nutzung, Zahlungsstatus lesen; Support-Zugriff beim Träger anfragen | Preise ändern |
| Buchhaltung | offen (ein Gründer) | Rechnungen, Gutschriften, Zahlungen, Mahnwesen, DATEV, Eingangsrechnungen | Preisliste ändern, eigene Zahlungsläufe allein freigeben |
| Vertrieb (AE) | die zwei Vertriebs-Gründer | eigene Leads und Deals, alle Kunden (Entscheidung 5.12.2026, abweichend vom ersten Plan „alle Leads, Deals“: Frappe CRM öffnet fremde Leads und Deals nur über eine Rolle, die auch die Einstellungen des CRM freigibt; die Geschäftsführung sieht alle); Angebote aus der Preisliste; Rechnungen und Zahlungsstatus eigener Kunden lesen | Preise ändern, Rechnungen buchen, Mandanten anlegen, ändern oder löschen, Massenexport |
| SDR | geplant 1 bis 2 | eigene Leads und Deals bis „Termin“ (Entscheidung 5.12.2026: fremde Leads liest der SDR nicht, Grund wie beim Vertrieb) | Angebote, Rechnungen, Kunden ändern, Export |
| Geschäftsführung | alle vier Gründer | Kennzahlen, Freigaben (Sperre, Löschung, Gutschrift ab 500 € netto durch eine zweite Person, bestätigt am 5.12.2026), Preisliste ändern mit zweiter Person, Rabatt am Abo setzen | – |
| HR | offen (ein Gründer) | Mitarbeitende, Urlaub, Ein- und Austritt | Diagnosen oder Atteste ablegen |
| Mitarbeitende | alle | eigener Datensatz, Urlaub, Auslagen, Zeiten | fremde Personaldaten |
| Steuerberater | extern | nur DATEV-Export, bei Bedarf befristet lesend auf Buchhaltung | Schreiben |
| Dienstkonten | Produkt-Schnittstelle, Bank | je ein Schlüssel mit Mindestrechten | – |

### Rechte in der Betreiber-Plattform

Heute darf jedes aktive Betreiberkonto alles. Künftig gelten drei Stufen, die im Produkt gebaut und dort vergeben werden. Vertrieb und SDR brauchen kein Konto mehr, weil sie Träger, Paket und Zustand in ERPNext sehen:

| Stufe | Wer | Darf |
| --- | --- | --- |
| Support | Onboarding und Support | Trägerliste sehen, Einladung erneut senden, Support-Zugriff anfragen, Zugang zurücksetzen |
| Verwaltung | Technik und Betrieb | Pakete, Schlüssel des Sprachmodells und KI-Einstellungen nur noch als Notweg pflegen (sonst im Backoffice), zurücksetzen, Notfallweg, Löschprobelauf. Anlegen und Sperren von Hand nur als Notweg, wenn ERPNext ausfällt |
| Löschen | Technik und Betrieb, zweite Person aus der GF | Träger löschen nur mit Vorschau, Sicherung, Wartungsfenster und Freigabe der zweiten Person |

Die Anmeldung an der Plattform bleibt, wie sie ist: Passwort und Pflicht-TOTP mit eigenen Sitzungen (Entscheidung D-7). Eine gemeinsame Anmeldung über Frappe entfällt. Sonst wäre das Frappe-Konto der Schlüssel zu den Sozialdaten der Träger. Die Kachel im Desk ist ein einfacher Link, der die Plattform beim richtigen Träger öffnet. Betreiberkonten legt die Technik per Skript auf dem Server an.

Das Backoffice greift über ein Dienstkonto mit genau neun Rechten zu (Vertrag `docs/schnittstelle/produkt.openapi.yaml`): Mandant anlegen, Paketwechsel anfragen, einschränken bzw. aufheben, Rechnung ablegen, Nutzung und Zustand lesen, „Was ist neu?“ pflegen, geplante Aktualisierung eintragen, Pakete pflegen, KI pflegen. Löschen kann das Dienstkonto nicht, den Schlüssel des Sprachmodells kann es nur neu setzen, nie lesen.

### Zwei-Personen-Regeln

- Zahlungsläufe und Lastschriften: eine Person bereitet vor, eine zweite gibt in der Bank frei.
- Träger löschen und Preisliste ändern: zwei Personen.
- Einschränkung bei Zahlungsverzug: Freigabe durch einen Gründer, der den Kunden nicht betreut.

**Hinweis zum CRM:** Wer „Gewonnen“ setzt, braucht in ERPNext das Recht, Kunden anzulegen, und für den Angebotsknopf das Recht, Angebote anzulegen ([Frappe-Doku](https://docs.frappe.io/crm/erpnext)).

## Eigenentwicklung

Die eigene App `tc_backoffice` bleibt klein: neun Bausteine, alle ohne Eingriff in den Kern. Sie läuft im selben Frappe wie CRM und ERPNext. Es gibt keine eigene Anmeldung und keine eigene Adresse: Wer im Desk angemeldet ist, sieht sie als eigene Kachel „Träger Complete“ auf dem Schreibtisch neben CRM und Helpdesk (Leo, 4.12.2026). Alle anderen Apps behalten ihre Namen, damit man immer weiß, wo man ist. Oben im Desk stehen unser Logo und „Träger Complete“, das ist eine Einstellung von Frappe. Ein Klick öffnet ihren Arbeitsbereich mit Kunden, Abos, Monatslauf, Mandaten, Einstellungen sowie Paketen und KI des Produkts. Ihre Felder und Knöpfe erscheinen direkt an Kunde, Abo und Rechnung. Alle Masken der eigenen App sind gewöhnliche Masken im Design von ERPNext (Formular, Liste, Workspace, Bericht); eine eigene Oberfläche gibt es nicht. Alle Apps bleiben jederzeit auf neue Stände ihres Zweigs aktualisierbar: kein Eingriff in fremden Code, Erweiterung nur über Custom Fields, Hooks, Fixtures und eigene DocTypes; jede Aktualisierung läuft vorher durch den Aktualisierungstest (BO-21) (Vorgabe 5.12.2026). Dazu kommen elf Arbeiten im Produkt. Diese plant Simon als Orchestrator als eigene Pakete. Die Schnittstelle wird vollständig im Dezember 2026 gebaut und steht am 1.1.2027. Eine Zwischenlösung mit Dateien gibt es nicht mehr.

### Arbeit im Produkt (Repository nomicon\_academy)

| Arbeit | Warum | Stand heute | Bis |
| --- | --- | --- | --- |
| Dienstkonto und Aufruf „Mandant anlegen“ | Die Übergabe vom Vertrieb wird ohne Handarbeit ein Mandant | Die Funktion im Produkt nimmt schon Paket, Weg, GF und Einladung an. Es fehlt der Zugang von außen: Jede Route braucht heute eine angemeldete Person. Heikler Bereich, mit Sicherheitsprüfung. Schutz: Ein zweiter Aufruf mit derselben Kundennummer legt nichts doppelt an, „nur lesen“ lässt sich je Stunde nur für wenige Mandanten setzen, jeder Aufruf steht im Protokoll des Produkts, und Auffälliges löst dort eine Meldung aus | 31.12.2026 |
| UE-Summe je Mandant, Standort, Paket und Monat (Buchungen minus Stornos, ohne übernommene UE, ohne „nicht abrechenbare“ UE). Nachträge und Stornos für frühere Monate getrennt mit ihrem Monat. UE aus Kursen zählen mit (Entscheidung 5.12.2026) | Grundlage jeder Rechnung | UE-Journal ist vorhanden, die Summe für den Betreiber fehlt (PRD-2, K-001). Heute bucht nur das Coaching ins UE-Journal, Kurse noch nicht: Das gehört zu dieser Arbeit, sonst sind die Rechnungen zu niedrig. Braucht eine Migration im Schema-Paket | 31.12.2026, Abruf über die Schnittstelle |
| Rollen für Betreiberkonten nach den drei Stufen oben | nicht jeder darf Träger löschen oder ändern | fehlt, jedes aktive Konto darf alles | 31.12.2026 |
| Weitere Aufrufe für das Dienstkonto: Paketwechsel anfragen, Laufzeitende übergeben, „nur lesen“ setzen und aufheben, Nutzung, Standorte, Zustand und Einrichtungsstand lesen | Abrechnung und Abgleich ohne Handarbeit | fehlt | 31.12.2026 |
| Zustand „Nur lesen“ für einen Träger | gestufte Einschränkung bei Zahlungsverzug und nach Kündigung | fehlt, es gibt aktiv, gesperrt und Test | 31.12.2026 |
| Wechselregel für Pakete (Upgrade sofort, Downgrade mit Frist, im Jahresvertrag kein Downgrade vor dem Laufzeitende), später Selbstbedienung für die GF des Trägers | eine Regel an einer Stelle | Wechsel mit Stichtag vorhanden, ohne Regel und Frist | Regel 31.12.2026, Selbstbedienung danach |
| Hilfe-Formular, das an support@ schickt | Kunden haben kein Portal | fehlt. Anmerkungen bleiben heute im Träger | 31.12.2026 |
| Rechnungen anzeigen: ERPNext übergibt jede gebuchte Rechnung als PDF, die Geschäftsführung des Trägers ruft sie im Produkt jederzeit ab | zusätzlich zur Mail, so entschieden | fehlt | 1. Quartal 2027 (Vorschlag) |
| Aufrufe für das Dienstkonto: „Was ist neu?“ anlegen, veröffentlichen und zurückziehen, geplante Aktualisierung eintragen und absagen, Liste der Funktionsschlüssel lesen | Pflege aus ERPNext statt in der Plattform (Leo, 4.12.2026) | Beides gibt es in der Plattform, aber nur für angemeldete Betreiber | 31.12.2026, als Letztes in der Reihenfolge |
| Aufrufe für das Dienstkonto: Pakete und KI pflegen (P-11, Auftragsdatei im Produkt `docs/umsetzung/pakete/P-11.md`): bilden auf die vorhandenen Dienste ab, keine Migration | Pakete und KI im Backoffice pflegen (Leo, 5.12.2026) | Dienste vorhanden, nur für angemeldete Betreiber | 31.12.2026, nach dem Dienstkonto |
| Optik der Plattform wie ERPNext: Die Seiten, die in der Plattform bleiben (Handgriffe an Trägerdaten, Notweg für Pakete und KI), sehen aus wie der Desk von ERPNext; die Einbindung bleibt wie oben beschrieben | ein Werkzeug, ein Erscheinungsbild für das Team (Vorgabe 5.12.2026) | im Design des Produkts | Vorschlag mit dem Verkleinern der Plattform |
| Plattform verkleinern: Seiten „Nutzung“, „Was ist neu? (Pflege)“ und „Geplante Aktualisierung“ entfernen, Seite „Träger“ auf die Handgriffe kürzen | Jede Aufgabe hat nur noch einen Ort | alle Seiten vorhanden | nach dem ersten Monatslauf im Februar 2027 (Vorschlag) |

Gegenüber dem ersten Entwurf entfallen zwei Arbeiten: die Anmeldung über Frappe (OIDC) und Meldungen vom Produkt ans Backoffice. Das Produkt darf nach außen nur AZAV Pilot erreichen, ERPNext holt deshalb immer selbst ab.

### Bausteine der eigenen App

| Nr. | Baustein | Inhalt | Bis |
| --- | --- | --- | --- |
| 1 | Grundeinrichtung | Custom Fields (Mandanten-ID, Paket am Abo, Laufzeit und Laufzeitende am Abo, Rechnungsempfänger zentral oder je Standort, Rechnungsformat am Kunden, Preisrechner im Deal, Einwände, Entscheider), Einstellungen für Jahresvertrag und Grundgebühr, eigene Kachel „Träger Complete“ auf dem Schreibtisch, Logo und Name oben im Desk, Workspaces, Rollenprofile, Druckvorlagen mit GiroCode, Projektvorlage, Kachel „Mandant öffnen“ als Link, Abgleich der Kunden mit dem Kundenstamm des Helpdesk | 31.12.2026 |
| 2 | Vertrag und Unterschrift | Vertragspaket aus Vorlagen in Documenso erzeugen, Mail zur Unterschrift, geprüfte Meldung „unterschrieben“ (Geheimnis prüfen, Status in Documenso nachlesen) setzt den Deal auf „Gewonnen“, PDF und Protokoll am Kunden, Link zum Lastschriftmandat | 31.12.2026 |
| 3 | Produkt-Schnittstelle | Mandant anlegen bei „Gewonnen“ (wiederholbar über die Kundennummer, mit Warteschlange, Wiederholung und Protokoll), Paketwechsel und Laufzeitende weitergeben, „nur lesen“ mit Grund (Zahlungsverzug oder Vertragsende) setzen und aufheben, laufender Abgleich in den eigenen DocType „Mandantenstatus“ (alle fünf Minuten und beim Öffnen des Kunden) von Zustand, Einrichtungsstand, Paket, Standorten und Zahlen, Nutzung holen, Tagesstand der Zahlen je Kunde für Insights, „Was ist neu?“ und geplante Aktualisierung ans Produkt übergeben | 31.12.2026 |
| 4 | Verbrauchszeilen in die Abo-Rechnung | DocType Nutzungsmeldung, Zeilen am 2. Werktag an den Entwurf hängen, Nachträge und Stornos als eigene Zeilen mit ihrem Monat, Nachlass im Jahresvertrag, automatische Prüfung, Buchung und Versand, Ausnahmeliste, anteilige Grundgebühr im ersten und letzten Monat, Kündigung (Vertragsende am Abo setzen, Standard-Knopf sperren, Schlussrechnung), Tests Cent-genau | 31.12.2026, erster echter Lauf am 2.2.2027 |
| 5 | Zahlung und Mahnung | Lastschrift über Revolut: Mandatsseite mit dem Fenster von Revolut, Mandatsverzeichnis, Bestätigung und Ankündigung, Einzug je Rechnung, Meldungen von Revolut annehmen und prüfen (Signatur, Status bei Revolut nachlesen; eingegangen, fehlgeschlagen, zurückgeholt). Dazu Mahnlauf, Vorschlag für den Nur-Lese-Zugang mit Freigabe, Aufhebung nach Zahlungseingang nur beim Grund „Zahlungsverzug“ | Mahnlauf 31.12.2026. Lastschrift bis dahin nach der Beschreibung gebaut, geprüft erst mit dem echten Konto nach der Firmengründung |
| 6 | Termine, Telefonie und Meetings | Terminbuchung SDR an AE über Microsoft Graph mit Teams-Link, Termin am Deal. Anrufe aus sipgate am Kunden und am Ticket. Später, nicht zum Start: KI-Auswertung der Teams-Termine (Zusammenfassung und Felder in den Deal, Nachfass-Entwurf mit Freigabe, Einwilligung und Löschfrist je Termin) | 31.12.2026, echt sobald Microsoft 365 und sipgate gebucht sind |
| 7 | Bank und Belege | Kontoumsätze und Belege aus Revolut holen, Eingangsrechnungen und Belege mit Claude Haiku auslesen, Entwurf zur Freigabe, Prüfregeln (Summen, Dublette, Lieferant) | 31.12.2026 im Testzugang, echt sobald das Revolut-Konto besteht |
| 8 | Ein- und Austritt | Hook: Austritt deaktiviert das Frappe-Konto, Checklisten aus dem Rollenprofil | 31.12.2026 |
| 9 | Rechnungen ans Produkt | Jede gebuchte Rechnung als PDF ans Produkt übergeben, damit Kunden sie dort abrufen | 1. Quartal 2027 (Vorschlag) |

Nicht Teil der eigenen App: Abo-Verwaltung, Mahnstufen, Wissensdatenbank, Berichte, Projektvorlage selbst. Das ist alles Standard.

## Technik und Betrieb

Alles läuft selbst gehostet bei Hetzner, die Anbieter sind aus dem Research übernommen. Das Backoffice hat einen eigenen Server, getrennt vom Server des Produkts (entschieden am 4.12.2026): Im Produkt liegen Sozialdaten, und ein Update oder Fehler im Backoffice darf es nicht berühren. Die Schnittstelle zwischen beiden besteht von Anfang an. Nur Apps und Images, die in der Testumgebung geprüft wurden, kommen in die Produktion.

**So wird entwickelt (Vorschlag):** Weder nur lokal noch direkt auf dem Server, sondern in drei Stufen. Erstens entsteht der Code der eigenen App in einem eigenen privaten Repository und wird in einer Wegwerf-Umgebung gebaut und getestet: Frappe im Container, in einer Cloud-Sitzung oder lokal. Nur dort ist der Entwicklermodus eingeschaltet. Zweitens baut die CI daraus das Image und spielt es auf test-office. Dort werden die Anbindungen an Documenso, Revolut, Microsoft und das Produkt geprüft, weil sie eine feste Adresse im Netz brauchen. Drittens geht dasselbe Image in die Produktion. Auf den Servern wird nichts von Hand zusammengeklickt: Felder, Rollen, Workspaces und Druckvorlagen liegen als Dateien in der eigenen App. So ist jede Änderung nachvollziehbar, auf beiden Servern gleich und übersteht jedes Update.

### Infrastruktur

| Bereich | Lösung |
| --- | --- |
| Produktion | office.traeger-complete.de auf einem eigenen Hetzner-Server, getrennt vom Produkt. Kein Kundenportal, deshalb keine zweite Domain |
| Testumgebung | test-office.traeger-complete.de, nur bei Bedarf hochgefahren, nur über IP-Freigabe oder VPN erreichbar, sichtbar als „TEST“ gekennzeichnet, verbunden nur mit der Testinstanz des Produkts (test.traeger-complete.de), nie mit dem echten Produkt |
| Bereitstellung | frappe\_docker mit fester `apps.json`. Die CI im privaten Repository der eigenen App testet und baut das Image, die Produktion bekommt genau das getestete Image. Die apps.json nennt je App den genauen Commit, nicht nur den Zweig. Der nächtliche Lauf hebt die Commits an und hält sie im Repository fest, so lässt sich jedes Image später genau so wieder bauen |
| Updates | Automatisch: Ein geplanter CI-Lauf prüft jede Nacht, ob ERPNext oder eine andere App auf ihrem Zweig neue Commits hat. Wenn ja, baut er ein neues Image, spielt es in die Testumgebung und führt die Tests der eigenen App und einen Rauchtest aus (Anmeldung, Rechnung anlegen, Ticket anlegen). In der Produktion liest der Rauchtest nur und legt nichts an, damit keine Rechnungsnummer verbraucht wird. Ist alles grün, geht dasselbe Image in der nächsten Nacht in die Produktion: vorher Wartungsmodus und Sicherung, danach Rauchtest. Bei Fehler geht es zurück auf das alte Image und, falls die Datenbank schon umgestellt wurde, auf die Sicherung von unmittelbar davor, mit Meldung in Raven. Das alte Image allein genügt dann nicht, weil es die umgestellte Datenbank nicht mehr lesen kann. Ist ein Test rot, bleibt die Produktion unverändert und Leo und Simon bekommen eine Meldung. Nur der Wechsel auf eine neue Hauptversion (z. B. v17) sowie die Updates von Raven und Insights laufen von Hand. Jede App nur mit Zweig `version-16`, Raven und Insights auf festem Stand (beide haben keinen Zweig version-16) |
| Sicherung | restic, verschlüsselt: Datenbank alle vier Stunden, Dateien täglich in die Hetzner Storage Box (die vorhandene Box des Produkts, mit eigenem Unterkonto). Eine zweite Kopie liegt an einem anderen Hetzner-Standort und lässt sich vom Server aus nicht löschen (Vorschlag). Tagesstände 30 Tage, Monatsstände 12 Monate. Wiederherstellung vierteljährlich testen und festhalten |
| Überwachung | Uptime Kuma auf einem kleinen eigenen Hetzner-Server, getrennt vom Backoffice-Server (Vorschlag). Alarme gehen nach Raven und zusätzlich auf einem zweiten Weg, der ohne den Backoffice-Server auskommt: Uptime Kuma schickt E-Mail und eine Mitteilung aufs Handy an Leo und Simon. Raven läuft auf dem Server, den es überwacht, und fällt mit ihm aus. Die eigene App meldet sich nach jedem Abgleich bei Uptime Kuma. Bleibt das aus, schlägt Uptime Kuma Alarm |
| Absicherung | HTTPS mit HSTS, Hetzner-Firewall, Ratenbegrenzung und fail2ban, `noindex`, Passkeys oder Zwei-Faktor für alle |
| Geheimnisse | 1Password mit Dienstkonten (auch für den Revolut-API-Schlüssel), Sicherungsschlüssel und der Frappe-Schlüssel encryption\_key zusätzlich offline. Ohne den encryption\_key sind nach einer Wiederherstellung alle in Frappe gespeicherten Passwörter und Schlüssel unlesbar |
| E-Mail | Hetzner-Postfächer mit SPF, DKIM, DMARC. In Frappe: rechnungen@ (ERPNext) und support@ (Helpdesk). Rechnungen und Mahnungen gehen mit dem Absender rechnungen@traeger-complete.de raus, technisch über ein SMTP-Relay in der EU |
| E-Mail-Archiv | MailStore oder piler für GoBD (Auswahl offen) |
| E-Signatur | Documenso Community Edition auf sign.traeger-complete.de, Versiegelung mit eigenem Zertifikat, Vorlagen mit Fassungsnummer |
| Betrieb | Leo und Simon können das System beide aufsetzen, wiederherstellen und aktualisieren. Betriebshandbuch im Repository |

**Sicherung und Ausfall, was vorgeschrieben ist:** Feste Zeiten nennt kein Gesetz. Die DSGVO verlangt, dass Daten nach einem Zwischenfall rasch wiederhergestellt werden können und dass das regelmäßig geprüft wird (Art. 32). Als Maßstab der Aufsichtsbehörden gilt der Baustein CON.3 des BSI: regelmäßige Sicherung nach festem Plan, eine Kopie getrennt vom System, Schutz vor fremdem Zugriff, geübte Wiederherstellung, alles dokumentiert. Empfohlen wird die Regel 3-2-1: drei Stände auf zwei Speichern, einer davon an einem anderen Ort ([Zusammenfassung zum hessischen Datenschutzbeauftragten](https://www.dr-datenschutz.de/mindestanforderung-an-ein-backup-konzept-als-tom-laut-hbdi/)). Für Sozialdaten kommt hinzu: Ein Bildungsträger muss Daten, die er von Agentur oder Jobcenter bekommt, so vertraulich behandeln wie die Behörde selbst (§ 78 SGB X, aus einer Zusammenfassung übernommen, den Wortlaut bestätigt der Anwalt). Sozialdaten liegen nur im Produkt, nicht im Backoffice. Im Backoffice gelten die GoBD: Rechnungen und Buchungen dürfen nicht verloren gehen. Daraus folgt der Vorschlag in den offenen Entscheidungen, Punkt 5.

**Verbindung zum Produkt:** Das Backoffice ruft app.traeger-complete.de auf, nie umgekehrt. Die Testumgebung test-office spricht nur mit der Testinstanz des Produkts unter test.traeger-complete.de, mit eigenem Dienstkonto und eigenem Schlüssel (Leo, 4.12.2026). Der Schlüssel der Produktion liegt nie auf test-office, und das echte Produkt nimmt Aufrufe nur von der Adresse des Produktionsservers an. Das Produkt lässt die Schnittstelle nur von der Adresse des Backoffice-Servers und nur mit dem Schlüssel des Dienstkontos zu. Der Schlüssel liegt in 1Password und als Geheimnis des Containers auf dem Server, außerhalb der gesicherten Dateien und nicht im Repository.

**Eingehende Meldungen von Documenso und Revolut:** Die eigene App verlässt sich nie auf eine Meldung allein, sonst könnte eine gefälschte Meldung einen Mandanten anlegen oder eine Zahlung buchen. Bei Revolut prüft sie die Signatur (HMAC SHA-256 über Zeitstempel und Inhalt, Zeitstempel höchstens fünf Minuten alt). Documenso schickt nur ein gemeinsames Geheimnis im Kopf der Meldung mit, keine Signatur über den Inhalt. In beiden Fällen liest die App deshalb den Status noch einmal direkt beim Anbieter nach, bevor sie einen Deal auf „Gewonnen“ setzt oder eine Zahlung bucht. Jede Meldung wird nur einmal verarbeitet.

**Abgleich fast in Echtzeit:** ERPNext fragt alle fünf Minuten in einem einzigen Aufruf, was sich seit dem letzten Mal geändert hat, und holt beim Öffnen eines Kunden dessen aktuellen Stand. Das trägt auch 1000 Träger ohne Last. Was ERPNext selbst auslöst (Mandant anlegen, Paketwechsel, Einschränkung), gilt sofort. Eine Sofortmeldung vom Produkt an das Backoffice ginge nur mit einer Ausnahme in den Sperrregeln des Produkt-Servers und ist deshalb nicht vorgesehen. Der Abgleich läuft vom ersten Tag an.

### Externe Dienste

| Dienst | Zweck | Ab | Kosten laut Research |
| --- | --- | --- | --- |
| Hetzner | Server, Storage Box, Postfächer | Start | vorhanden |
| Revolut Business Grow | Geschäftskonto, Kontoumsätze und Belege per API, SEPA-Lastschrift über die Merchant API (0,6 %, höchstens 5 €, plus 0,20 € je Einzug), Erstattung von Auslagen | nach der Firmengründung | 35 € im Monat |
| GoCardless | Zurückgestellt (Leo, 4.12.2026). Späterer Weg für die SEPA-Lastschrift, mit Auszahlung auf das Geschäftskonto bei Revolut | später, wenn es sich rechnet | 1 % plus 0,20 €, höchstens 1,00 € je Einzug, 5 € je fehlgeschlagenem Einzug, 50 € im Monat für den eigenen Namen |
| Zweitkonto bei einer deutschen Bank | Absicherung, Ausweich für Lastschrift | Start | je nach Bank |
| Microsoft 365 Business Basic | Teams und Outlook für Kundenmeetings und Terminbuchung, später Transkripte, nur Vertrieb | Start | 6,07 € je Nutzer im Monat |
| sipgate business S | Telefonie für Support und Vertrieb. Die Anbindung ist ab Start eingerichtet, der Vertrag kann später folgen | Start | 12,95 € je Nutzer im Monat |
| 1Password | Passwörter, Dienstkonten | Start | vorhanden |
| SMTP-Relay (EU) | Rechnungen, Mahnungen, Zahlungsbestätigungen | Start | gering |
| Raven Cloud | Push-Nachrichten von Raven | Start | – |
| Steuerberater | DATEV, Jahresabschluss, Lohn | Start | nach Vereinbarung |
| Stripe | Kreditkarte | später | nur Transaktionsgebühren |
| Claude Haiku über einen Anbieter mit Verarbeitung in der EU; Azure-Abo für Teams-Transkripte erst mit der KI-Auswertung der Termine | Eingangsrechnungen und Belege auslesen, Meeting-Auswertung | Start | nach Nutzung |

AV-Verträge sind nötig mit Hetzner, Microsoft, sipgate, Revolut, dem SMTP-Relay, Raven Cloud und dem KI-Anbieter, später mit GoCardless und Stripe.

## Abgleich mit Produkt und Plattform

Am 4.12.2026 wurden die Annahmen des Plans am Code des Produkts geprüft. Fünfzehn Punkte haben den Plan verändert oder bestätigt.

| Annahme im ersten Entwurf | Stand im Code | Folge im Plan |
| --- | --- | --- |
| Pakete heißen 1, 2, 3 | Basic, Premium, Ultra, ohne Preise | Namen übernommen, Preise stehen nur in ERPNext |
| UE sind ganze Zahlen | Hundertstel (Ist-Minuten geteilt durch 45) | Mengen mit zwei Nachkommastellen |
| Der Monatsabschluss liefert die Abrechnungsmenge | Der Abschluss gehört dem Träger, lässt sich wieder öffnen und betrifft dessen Abrechnung mit Kostenträgern | Zählung nach Erfassungszeitpunkt im UE-Journal, ohne Abschluss |
| Übernommene UE sind nicht erkennbar | Das Journal kennt die Quelle „Migration“ | übernommene UE werden nicht berechnet |
| Das Produkt meldet Ereignisse ans Backoffice | Das Produkt darf nach außen nur AZAV Pilot erreichen | ERPNext holt immer selbst ab |
| Die Plattform hat eine Schnittstelle oder lässt sich leicht öffnen | keine API, kein Dienstkonto, jede Route braucht eine angemeldete Person | neue Arbeit im Produkt, bis 31.12.2026 |
| Anmeldung an der Plattform über Frappe | Passwort und Pflicht-TOTP mit eigenen Sitzungen (D-7) | keine gemeinsame Anmeldung, die Kachel ist ein Link |
| Frappe-Rollen steuern die Plattform direkt | keine Betreiberrollen, Konten entstehen per Skript auf dem Server | Stufen im Produkt, Vergabe nach Rollenprofil per Checkliste |
| Nur-Lese-Zugang bei Zahlungsverzug | nur aktiv, gesperrt, Test. Eine Sperre beendet alle Sitzungen | neue Arbeit im Produkt, bis 31.12.2026 |
| Paketwechsel mit Regel | Wechsel je Tag mit Stichtag, ohne Upgrade, Downgrade oder Frist | Regel wird im Produkt gebaut |
| Mandant anlegen braucht neue Felder | Der Aufruf kennt schon Paket, Weg (Manuell oder AZAV Pilot), GF und Einladung | passt, ERPNext liefert diese Angaben |
| Löschen lässt sich aus dem Backoffice anstoßen | Löschen sperrt kurz alle Träger, nur im Wartungsfenster und auf Anweisung von Simon (K-235 offen) | bleibt Handarbeit in der Plattform |
| Die Einrichtungsmail geht sofort raus | Der Mailversand der Produktion geht bis 1.1.2027 nur an sechs Pilotnutzer | vor dem ersten Kunden umstellen |
| Sicherung mit restic wie im Research | Das Produkt sichert mit pg\_dump, age und rsync in eine Storage Box | Box mitnutzen, eigenes Unterkonto |
| Die Trägerliste der Plattform trägt 600 bis 1000 Kunden | Die Liste lädt alles in den Browser, 25 je Seite, ohne Umsatz und Zahlung | Die Übersicht liegt in ERPNext (Abo-Liste), die Plattform bleibt die Technik-Sicht |

Noch nicht geprüft: das Abo-Modul im laufenden System (bisher nur der Code gelesen), die Lastschrift über Revolut (dafür gibt es keinen Testzugang) und die deutschen Zusatz-Apps unter Version 16. Ebenfalls ungeprüft: ob die E-Rechnungs-App die XML-Datei selbst an die Rechnung hängt und ob Helpdesk sein Feld für den ERPNext-Kunden selbst füllt. Das klärt die Testumgebung, die Lastschrift erst das echte Konto.

**Merkposten für den Bau** (Stand 4.12.2026, ändern nichts am Aufbau):

- ERPNext verlangt, dass das Enddatum eines Abos nach dem ersten Abrechnungsmonat liegt. Eine Kündigung, die schon im ersten Monat wirkt, braucht deshalb einen eigenen Testfall im Durchstich. Das ist am Code gelesen, nicht im laufenden System getestet.
- Vertragsende hat Vorrang vor Zahlungsverzug. Erreicht ein Kunde im Zahlungsverzug sein Vertragsende, wechselt der Grund für „nur lesen“ auf „Vertragsende“, damit eine späte Zahlung ihn nicht freischaltet.

## Fahrplan

Am 1.1.2027 steht alles: Vertrieb, Support, Onboarding, die Schnittstelle zum Produkt, Abrechnung, Zahlung, Mahnung, Telefonie und Teams-Termine. Gebaut und eingerichtet wird im Dezember 2026. Was ein Konto bei einem Anbieter braucht, das es erst nach der Firmengründung gibt, ist bis dahin fertig angelegt und im Testzugang geprüft und wird danach nur noch eingeschaltet. Vier Wochen über die Feiertage sind dafür sehr knapp, vor allem für die Arbeiten im Produkt. Deshalb steht unter dem Fahrplan, was zuerst fertig sein muss, falls es eng wird.

1. **Bis 11.12.2026, Testumgebung:** Eigener Server mit frappe\_docker und fester `apps.json` unter test-office.traeger-complete.de, alle fünfzehn Apps (Raven und Insights auf festem geprüftem Stand) auf `version-16`, Firma mit SKR04, Rollenprofile, Preisliste mit Grundgebühr, Druckvorlagen, Projektvorlage, Code-Prüfung der Passkeys-App gleich zu Beginn (fällt sie durch, gilt die eingebaute Zwei-Faktor-Anmeldung). Simon plant die zehn Pakete im Produkt und startet Dienstkonto, UE-Summe und Betreiberrollen.
2. **Bis 18.12.2026, Schnittstelle und Abrechnung:** Im Produkt stehen Mandant anlegen, Abgleich, Nutzung, Standorte, Wechselregel und der Zustand „Nur lesen“. In der eigenen App stehen Grundeinrichtung, Vertrag und Unterschrift über Documenso auf sign.traeger-complete.de, die Produkt-Schnittstelle und die Verbrauchszeilen in der Abo-Rechnung. Dazu gehört ein früher Durchstich auf test-office mit unbezahlter Rechnung, Kündigung zum 15. und Paketwechsel mitten im Monat, weil er die festen Einstellungen des Abo-Moduls und die Verbrauchszeilen auf einmal prüft.
3. **Bis 23.12.2026, Zahlung, Telefonie, Termine:** Lastschrift über Revolut nach der Beschreibung gebaut, Mahnlauf im Test, Anbindung von sipgate, Terminbuchung mit Teams-Link, Bank und Belege, Hilfe-Formular im Produkt, Ein- und Austritt.
4. **Bis 31.12.2026, Produktion:** dasselbe Image auf office.traeger-complete.de, Sicherung mit Wiederherstellungsprobe, support@ und rechnungen@ angebunden, Webformular der Website auf das CRM. Vorher auf test-office der Probelauf eines ganzen Monats mit Testdaten, damit in der Produktion keine Testrechnungen die Nummernkreise belegen: Vertrag, Mandant, UE, Rechnung, Zahlung, Mahnung, Nur-Lese-Zugang. Im Produkt: Mailversand auf Echtversand. Bis zu diesem Tag wird nur bis zur Testumgebung entwickelt, und die bisherige Plattform des Produkts läuft unverändert weiter (Leo, 4.12.2026). Beim Umschalten werden die Träger, die es dann schon gibt, als Kunde mit Abo in ERPNext angelegt und über die Mandanten-ID verknüpft.
5. **1.1.2027, Start:** Alles läuft. Eingeschaltet wird nach der Firmengründung, was ein eigenes Konto braucht: Revolut mit der Lastschrift und sipgate.
6. **2.2.2027, erste Rechnung:** Monatslauf für Januar. Beim ersten Lauf ist der automatische Versand noch aus, jede Rechnung wird einmal angesehen. Danach läuft er automatisch. DATEV-Export vom Steuerberater abnehmen lassen.
7. **1. Quartal 2027:** Rechnungen im Produkt abrufbar (Vorschlag zum Termin), danach Selbstbedienung für den Paketwechsel. Später: KI-Auswertung der Teams-Termine.
8. **Danach kommen nur Inhalte dazu:** Lernvideos in Learning mit eigenem Lernzugang für Kunden (Anfang Q3 2027), Dashboards und Berichte in Insights.

**Falls es eng wird, gilt diese Reihenfolge:** zuerst Mandant anlegen, Abgleich und Nutzung, denn ohne sie gibt es keinen Kunden und keine Rechnung. Dann die Abrechnung. Dann Zahlung und Mahnung, die erst im Februar gebraucht werden. Zuletzt Bank und Belege sowie „Was ist neu?“ und geplante Aktualisierung aus ERPNext. Solange diese beiden fehlen, werden sie weiter in der Plattform gepflegt.

**Wartet auf die Firmengründung:** das Geschäftskonto bei Revolut (IBAN und GiroCode auf der Rechnung, Kontoabruf), die Lastschrift (Gläubiger-ID der Bundesbank, Freischaltung bei Revolut, erster echter Test), Steuernummer und USt-ID auf Vertrag und Rechnung. Der erste Vertrag und die erste Rechnung brauchen die gegründete Firma. Bis dahin ist alles angelegt, und jeder Dienst wird mit einem Schalter in den Einstellungen eingeschaltet.

Vor dem ersten Vertrag müssen die Vorlagen für Vertrag, AGB und AV-Vertrag vom Anwalt aufgesetzt sein. Vor der ersten echten Rechnung müssen außerdem stehen: GoBD-Verfahrensdokumentation, lückenlose Nummernkreise und E-Mail-Archiv.

## Offene Entscheidungen

Hier stehen nur noch die offenen Punkte. Was entschieden ist, steht im Text an seiner Stelle (Stand 4.12.2026).

| Nr. | Frage | Vorschlag | Wer klärt |
| --- | --- | --- | --- |
| 1 | Wie hoch ist die Grundgebühr? | Der Betrag fehlt noch, er wird in ERPNext gepflegt | Leo |
| 3 | Wer übernimmt Buchhaltung und HR unter den Gründern? | Ein Vertriebs-Gründer für beides, damit Technik und Geld getrennt sind | Gründer |
| 4 | Lastschrift zum Start: über Revolut selbst bauen oder zunächst nur Überweisung? | Zunächst nur Überweisung. Bis zur Antwort steht im Plan die Lastschrift über Revolut | Leo |
| 5 | Ausfallzeit und Datenverlust, die höchstens hinnehmbar sind? | Backoffice höchstens 4 Stunden Datenverlust und 1 Arbeitstag Ausfall. Für das Produkt mit den Sozialdaten strenger, etwa 1 Stunde und 4 Stunden. Ein Gesetz nennt keine festen Zeiten, siehe Technik und Betrieb | Leo, für das Produkt Simon |
| 6 | Umsatzsteuerlage der Kunden und DATEV-Export | Vor dem 2.2.2027 klären. Dabei auch: Form des Monatsberichts für den Lohn und wer die Abschreibung der Anlagen führt | Leo mit dem Steuerberater |
| 7 | Wird heute ein Träger gelöscht, sind für kurze Zeit alle anderen Träger gesperrt. Wird das umgebaut, bevor es viele Kunden gibt (K-235)? | Vor dem 100. Kunden lösen, bis dahin nur im angekündigten Wartungsfenster löschen | Simon |
| 8 | Vertrag, AGB und AV-Vertrag | Ein Anwalt setzt alles auf, vor dem ersten Vertrag. Er legt auch fest, ob sich der Jahresvertrag verlängert | Anwalt |
| 9 | Ab wann sehen Kunden ihre Rechnungen im Produkt? | 1. Quartal 2027 | Leo |
| 10 | Bleiben Support-Zugriff, Löschen und wenige Betreiberkonten in der Plattform des Produkts? | Ja, weil dort die Daten der Träger liegen | Leo |
