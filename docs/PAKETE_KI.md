# Pakete und KI des Produkts im Backoffice pflegen

Pakete und Smart (die KI im Produkt) werden im Backoffice gepflegt: Kachel „App Control“, oben die Karten „Pakete“ und „KI“, je Bereich eine Seite mit den Begriffen der Plattform. Das Produkt bleibt die Wahrheit. Es speichert, prüft und wendet an (Funktionen je Paket bei jeder Anfrage, Smart ab der nächsten Nachricht). Das Backoffice zeigt den Stand des Produkts und schickt Änderungen über die Schnittstelle (Vertrag `docs/schnittstelle/produkt.openapi.yaml`, Rechte `pakete.pflegen` und `ki.pflegen`).

## Masken

| Maske | Inhalt | Wirkung im Produkt |
|---|---|---|
| Pakete (`TC Pakete`, eine Seite) | Oben Basic, Premium und Ultra nebeneinander: Name, Beschreibung, Zahl der Träger, Preis je UE (aus der Preisliste). Darunter wie in der Plattform: aufklappbar „Grundfunktionen“ (Tabelle, fest in jedem Paket), dann „Zusatzfunktionen“ in den Bereichen der Plattform (Personal, Teilnehmende, Vertrieb und Vermittlung, Website und Anbindungen, KI, Weitere Funktionen) mit je einem Haken für Basic, Premium und Ultra; ein Haken setzt die größeren Pakete mit, Abwählen nimmt die kleineren mit. Der Haken „Grundfunktion“ verschiebt eine Funktion zwischen beiden Tabellen (neue Zusatzfunktion zunächst nur in Ultra); das Produkt bekommt dafür `grundfunktionen` in `PUT /pakete`. „Änderungen speichern“ fragt wie die Plattform „Gilt ab“: ab dem nächsten Monatsersten (Vorgabe) oder sofort; ohne geänderte Haken nur „Sofort“, das gespeicherte, noch nicht geltende Haken vorzieht (sonst „Es gibt nichts zu speichern.“). „Name ändern“ (Menü je Paket) ändert Name und Beschreibung sofort, die gespeicherten Haken gehen unverändert mit. Hinweis über der Tabelle, wenn Träger noch ein bisheriges Paket haben (`altbestand` aus `GET /pakete`). Hat jemand in der Plattform inzwischen gespeichert (409 `stand_veraltet`), zeigt die Maske sofort den neuen Stand und sagt das. Grundfunktionen und Abgleich eingeklappt | neue Paketversion; Basic ⊆ Premium ⊆ Ultra wird schon beim Speichern geprüft |
| KI (`TC KI Einstellungen`, Reiter Smart, Schlüssel, Anweisungen, Abgleich) | Smart: „Smart für alle Träger“, „Modell und Grenzen“ (Anbieter Claude-API oder AWS Bedrock, Standardmodell nur aus der Liste des Produkts, Region, Freigegebene Fachquellen, Websuchen je Tag und Träger, Kostenwarnung je Tag und Träger in US-Dollar), „Beratung und Aufwand“. Werte im Vertrag wie im Produkt (`anthropic`/`bedrock`, `low`/`medium`/`high`). Schlüssel: Stand je Schlüssel und Felder „Neuer Schlüssel für Smart“ und „für den Prüfstand“. Anweisungen: geltende Fassung mit Text, Knöpfe „Neue Fassung“ und „Alle Fassungen“. Knopf „Verbindung testen“ je Schlüssel (nur Technik): Das Produkt prüft den dort hinterlegten Schlüssel mit einer kleinen Anfrage, geändert wird nichts | ab der nächsten Nachricht |
| KI-Anweisungen (`TC KI Anweisung`) | Fassungen der Anweisungen. „Neue Fassung“ übernimmt den geltenden Text; veröffentlicht wird nur mit dem Bericht eines grünen Prüfstand-Volllaufs. „Prüfstand bewerten“ zeigt vor dem Veröffentlichen je Ziel Ergebnis und Ziel, ohne etwas zu ändern. „Auf diese Fassung zurückfallen“ veröffentlicht einen früheren Text neu | ab der nächsten Nachricht |
| Kunde, Abschnitt „Smart (KI im Produkt)“ | Smart für diesen Träger aus, eigenes Modell | ab der nächsten Nachricht; erst wenn der Mandant angelegt ist |

Preise je UE bleiben in der Preisliste von ERPNext und ändern sich über „Preisänderungen“ (Knopf „Preisänderungen“ auf der Seite Pakete).

## Ablauf

- Speichern legt einen Auftrag in der Warteschlange an (`TC Produktauftrag`, Arten `pakete`, `ki`, `ki_anweisung`, `ki_traeger`), je Art streng nacheinander. Die Nutzlast entsteht erst beim Ausführen aus dem aktuellen Stand der Maske; zwei schnelle Änderungen bauen so aufeinander auf.
- Das Feld „Übergabe“ zeigt „Wird übergeben“, nach der Antwort des Produkts „Im Produkt“ mit dessen Stand, bei Ablehnung „Fehler“ mit der Kennung (etwa `paket_reihenfolge`, `ki_schluessel_fehlt`, `pruefstand_nicht_gruen`, `stand_veraltet`). Zusätzlich gibt es den Alarm in Raven wie bei jedem gescheiterten Auftrag.
- Die Funktionsliste und die erste Belegung der Pakete liegen als Vorgabe in `tc_backoffice/produkt_katalog.json` (Kopie aus dem Produkt: `feature-catalog.ts`, `plans.ts`; der Simulator nutzt dieselbe Datei, ein Test prüft die Gleichheit). Eine frische Site zeigt sie, auch ohne Verbindung zum Produkt (Übergabe leer, Stand 0), bis „Aus dem Produkt laden“ den echten Stand holt. Neue Funktionen im Produkt erscheinen beim nächsten Lesen von selbst.
- Gelesen wird beim Öffnen der Masken, mit „Aus dem Produkt laden“ und stündlich. Solange ein Auftrag offen ist, überschreibt das Lesen nichts. Ohne Neues im Produkt speichert das Lesen die Maske nicht (sonst schlüge das nächste Speichern mit „inzwischen geändert“ fehl).
- `stand_veraltet` heißt: In der Plattform wurde inzwischen gespeichert (Notweg). „Aus dem Produkt laden“ und die Änderung erneut eintragen.

## Schlüssel des Sprachmodells

- Eingetragen wird er auf der Seite KI, Reiter „Schlüssel“. Das Feld ist ein Passwortfeld: Frappe speichert es verschlüsselt, angezeigt wird es nie wieder.
- Beim Speichern geht der Schlüssel im selben Aufruf `PUT /ki` als `schluessel_neu` ans Produkt (nur hinein, nie heraus) und wird dort gespeichert. Danach löscht das Backoffice ihn, bei Erfolg wie bei Fehler. In der Nutzlast des Auftrags und im Schnittstellenprotokoll steht er nie.
- Angezeigt wird nur „Hinterlegt, endet auf …“ oder „Noch nicht hinterlegt“, gelesen aus dem Produkt.
- Ein Schlüssel muss 20 bis 500 Zeichen aus Buchstaben, Ziffern und `_+/=-` haben (wie im Produkt).

## Bewusst nicht im Backoffice

- Meldungen, Rückmeldungen und Kosten je Träger stehen seit dem 5.12.2026 auf der Seite „KI“ (siehe `docs/PLATTFORM_VERWALTUNG.md`). Sie werden live aus dem Produkt gelesen und nicht im Backoffice gespeichert; Rückmeldungen kommen bereinigt und ohne Personen.
- Das KI-Auslesen von Belegen (Tab „Bank und Belege“ in den TC Einstellungen) ist eine eigene Einstellung des Backoffice und hat mit Smart nichts zu tun.

## Rechte

Pflegen und Schlüssel eintragen: System Manager und Rolle TC Technik (Rollenprofil „TC Technik und Betrieb“). Smart je Träger am Kunden ebenso, zusätzlich auf dem Server geprüft. Lesen: Geschäftsführung, Onboarding und Support. Alle anderen sehen die Masken nicht. Anlegen und Löschen von Paketen gibt es nicht; Fassungen der Anweisungen lassen sich nur als Entwurf löschen.

## Gegenstück im Produkt

Die Routen für das Dienstkonto fehlen im Produkt noch; bis dahin läuft alles gegen den Simulator (`simulatoren/produkt/`). Auftragsdatei im Produkt: `docs/umsetzung/pakete/P-11.md` (hängt am Dienstkonto P-1). Paketname im Vertrag `basic` entspricht der Stufe `STANDARD` im Produkt.

## Plattform-Einstellungen

Eigene Seite „Plattform-Einstellungen“ in App Control → Produkt (DocType `TC Plattform Einstellungen`, Logik
`plattform_einstellungen.py`). Inhalt wie die übrigen Abschnitte der Seite „Pakete“ der Plattform:

- Regeln für Pakete: „Paketwechsel ab“ (`plans.change_on`, `any_day` oder `month_start`).
- Gesperrte E-Mail-Domains (`mail.blocked_domains`, höchstens 50, Vorgabe `azav-pilot.de`); Prüfung der Form wie im Produkt.
- Wetter auf der Startseite (`startseite.wetter`, Vorgabe aus).

Je geänderte Einstellung ein Auftrag der Art `einstellung` (Schlüssel = Name der Einstellung) an
`PUT /einstellungen/{schluessel}` mit dem zuletzt gelesenen Stand; Konflikt = 409 `stand_veraltet`. Gelesen wird beim
Öffnen, auf Knopfdruck und stündlich (`GET /einstellungen/{schluessel}`). Gegenstück im Produkt fehlt noch (Dienstkonto).
