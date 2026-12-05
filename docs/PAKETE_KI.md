# Pakete und KI des Produkts im Backoffice pflegen

Pakete und Smart (die KI im Produkt) werden im Backoffice gepflegt: Kachel „Träger Complete“, Abschnitt „Produkt: Pakete und KI“. Das Produkt bleibt die Wahrheit. Es speichert, prüft und wendet an (Funktionen je Paket bei jeder Anfrage, Smart ab der nächsten Nachricht). Das Backoffice zeigt den Stand des Produkts und schickt Änderungen über die Schnittstelle (Vertrag `docs/schnittstelle/produkt.openapi.yaml`, Rechte `pakete.pflegen` und `ki.pflegen`).

## Masken

| Maske | Inhalt | Wirkung im Produkt |
|---|---|---|
| Pakete (`TC Paket`, genau drei: basic, premium, ultra) | Name, Beschreibung, Haken je Zusatzfunktion, „Geänderte Funktionen gelten sofort / ab dem nächsten Monatsersten“; zur Ansicht Grundfunktionen, Zahl der Träger, Artikel und Preis je UE | neue Paketversion; Basic ⊆ Premium ⊆ Ultra wird schon beim Speichern geprüft |
| KI-Einstellungen (`TC KI Einstellungen`) | Smart an/aus für alle, Anbieter (Claude API oder AWS Bedrock mit Region in der EU), Modell (nur aus der Liste des Produkts), Aufwand, Beratung durch ein stärkeres Modell, Websuchen je Träger und Tag, Kostenwarnung in US-Dollar, Fachquellen | ab der nächsten Nachricht |
| KI-Anweisungen (`TC KI Anweisung`) | Fassungen der Anweisungen. „Neue Fassung“ übernimmt den geltenden Text; veröffentlicht wird nur mit dem Bericht eines grünen Prüfstand-Volllaufs. „Auf diese Fassung zurückfallen“ veröffentlicht einen früheren Text neu | ab der nächsten Nachricht |
| Kunde, Abschnitt „Smart (KI im Produkt)“ | Smart für diesen Träger aus, eigenes Modell | ab der nächsten Nachricht; erst wenn der Mandant angelegt ist |

Preise je UE bleiben in der Preisliste von ERPNext und ändern sich über „Preisänderungen“ (Knopf „Preis ändern“ an der Paket-Maske).

## Ablauf

- Speichern legt einen Auftrag in der Warteschlange an (`TC Produktauftrag`, Arten `pakete`, `ki`, `ki_anweisung`, `ki_traeger`), je Art streng nacheinander. Die Nutzlast entsteht erst beim Ausführen aus dem aktuellen Stand der Maske; zwei schnelle Änderungen bauen so aufeinander auf.
- Das Feld „Übergabe“ zeigt „Wird übergeben“, nach der Antwort des Produkts „Im Produkt“ mit dessen Stand, bei Ablehnung „Fehler“ mit der Kennung (etwa `paket_reihenfolge`, `ki_schluessel_fehlt`, `pruefstand_nicht_gruen`, `stand_veraltet`). Zusätzlich gibt es den Alarm in Raven wie bei jedem gescheiterten Auftrag.
- Gelesen wird beim Öffnen der Masken, mit „Aus dem Produkt laden“ und stündlich. Solange ein Auftrag offen ist, überschreibt das Lesen nichts.
- `stand_veraltet` heißt: In der Plattform wurde inzwischen gespeichert (Notweg). „Aus dem Produkt laden“ und die Änderung erneut eintragen.

## Bewusst nicht im Backoffice

- Der Schlüssel des Sprachmodells: Ihn setzt die Technik in der Plattform. Das Backoffice zeigt nur, ob einer hinterlegt ist (letzte Zeichen). So liegt er nie in der Datenbank oder Warteschlange von ERPNext.
- Meldungen, Rückmeldungen und Kosten je Träger aus Smart: Sie bleiben in der Plattform, weil sie Inhalte aus der Arbeit der Träger berühren.
- Das KI-Auslesen von Belegen (Tab „Bank und Belege“ in den TC Einstellungen) ist eine eigene Einstellung des Backoffice und hat mit Smart nichts zu tun.

## Rechte

Pflegen: Rollenprofil „TC Technik und Betrieb“. Lesen: Geschäftsführung, Onboarding und Support. Alle anderen sehen die Masken nicht. Anlegen und Löschen von Paketen gibt es nicht; Fassungen der Anweisungen lassen sich nur als Entwurf löschen.

## Gegenstück im Produkt

Die Routen für das Dienstkonto fehlen im Produkt noch; bis dahin läuft alles gegen den Simulator (`simulatoren/produkt/`). Auftragsdatei im Produkt: `docs/umsetzung/pakete/P-11.md` (hängt am Dienstkonto P-1). Paketname im Vertrag `basic` entspricht der Stufe `STANDARD` im Produkt.
