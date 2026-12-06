# Anbindung der Plattform an das Backoffice

Anleitung für Simon (Plattform, Repository `nomicon_academy`). Stand: 6.12.2026, Vertrag auf `main` von `tc_backoffice`.

## Kernaussage

Das Backoffice (Frappe/ERPNext, App `tc_backoffice`) ist fertig gebaut und gegen einen Simulator der Plattform getestet. Damit es mit der echten Plattform arbeitet, braucht die Plattform eine neue, eigene Schnittstelle unter `/api/betreiber/v1` mit einem Dienstkonto. Sie bildet fast nur auf Dienste ab, die es in der Plattform schon gibt. Neu sind im Kern: das Dienstkonto, die Kundennummer am Mandanten, die UE-Summe für die Rechnung, der Zustand „nur lesen“ und die Wechselregel für Pakete.

Maßgeblich ist der Vertrag [`docs/schnittstelle/produkt.openapi.yaml`](schnittstelle/produkt.openapi.yaml). Der Simulator [`simulatoren/produkt/produkt_sim.py`](../simulatoren/produkt/produkt_sim.py) zeigt das erwartete Verhalten in jedem Fall, auch bei Fehlern. Wo diese Anleitung und der Vertrag sich widersprechen, gilt der Vertrag.

Die Testumgebung des Backoffice läuft: <https://test-office.traeger-complete.de>. Die Produktion folgt später unter `office.traeger-complete.de`.

## Inhalt

1. [Überblick](#1-überblick)
2. [Reihenfolge der Arbeiten in der Plattform](#2-reihenfolge-der-arbeiten-in-der-plattform)
3. [Regeln für jeden Aufruf](#3-regeln-für-jeden-aufruf)
4. [Die Aufrufe im Einzelnen](#4-die-aufrufe-im-einzelnen)
5. [Fachregeln, die über Geld entscheiden](#5-fachregeln-die-über-geld-entscheiden)
6. [Kundennummer und Bestandsträger](#6-kundennummer-und-bestandsträger)
7. [Testen](#7-testen)
8. [Inbetriebnahme auf der Testumgebung](#8-inbetriebnahme-auf-der-testumgebung)
9. [Produktion](#9-produktion)
10. [Geheimnisse](#10-geheimnisse)
11. [Wenn sich der Vertrag ändern muss](#11-wenn-sich-der-vertrag-ändern-muss)
12. [Offene Punkte](#12-offene-punkte)
13. [Anhang: Fehlerkennungen](#13-anhang-fehlerkennungen)

---

## 1. Überblick

**Richtung.** Das Backoffice ruft die Plattform, nie umgekehrt. Die Plattform braucht keinen Zugang nach außen, keinen Webhook und keine Kenntnis über das Backoffice. Alles, was das Backoffice wissen muss, holt es selbst ab (alle fünf Minuten, stündlich, täglich).

**Wer ist die Wahrheit.**

| Daten | Führend | Bemerkung |
| --- | --- | --- |
| Kunde, Vertrag, Abo, Preise, Rechnungen, Mahnungen | Backoffice | Die Plattform kennt nur das Ergebnis (Mandant, Paket, Laufzeitende, „nur lesen“, Rechnungs-PDF). |
| Mandant, Einrichtung, Standorte, Zahlen, UE-Journal | Plattform | Das Backoffice liest nur. |
| Inhalt der drei Pakete, Plattform-Einstellungen, Smart (KI), „Was ist neu?“, geplante Aktualisierung | Plattform | Das Backoffice ist die Pflegeoberfläche (Bereich „App Control“). Die Plattform speichert, prüft und wendet an wie heute. Jeder schreibende Aufruf nennt den gelesenen `stand`. |

**Umgebungen.**

| Backoffice | ruft Plattform unter | Zustand |
| --- | --- | --- |
| Testumgebung `test-office.traeger-complete.de` (Hetzner, Server `tc-backoffice-test`, IPv4 `78.18.7.92`) | `https://test.traeger-complete.de/api/betreiber/v1` (Testportal) | Backoffice läuft; Schalter „Schnittstelle zum Produkt“ bleibt aus, bis die Gegenseite steht. |
| Produktion `office.traeger-complete.de` (Server `tc-backoffice`, folgt) | `https://app.traeger-complete.de/api/betreiber/v1` | Server noch nicht eingerichtet. |
| Entwicklung (Docker, CI) | `http://produkt-sim:8099/api/betreiber/v1` (Simulator) | läuft in jedem Testlauf. |

Die Testumgebung des Backoffice spricht nie mit der echten Plattform und umgekehrt. Test und Produktion haben getrennte Schlüssel.

**Was ohne diese Schnittstelle läuft.** Der Knopf „Mandant öffnen“ am Kunden ist nur ein Link in die Plattform (`…/plattform/mandanten/{mandant_id}`), dort meldet man sich wie bisher an. Die Betreiberkonten und die Seiten der Plattform-Verwaltung bleiben als Notweg in der Plattform, bis sie verkleinert wird (P-10).

---

## 2. Reihenfolge der Arbeiten in der Plattform

Die Nummern stammen aus dem Backoffice-Plan. Für die erste echte Rechnung reichen P-1, P-4 und P-2. Alles andere kann danach folgen; das Backoffice wartet geduldig (siehe Abschnitt 3, „Fehlerverhalten“).

| Reihenfolge | Paket | Inhalt | Aufrufe | Braucht das Backoffice für |
| --- | --- | --- | --- | --- |
| 1 | **P-1** Dienstkonto und Mandant | Anmeldung per Schlüssel, Rechte des Dienstkontos, Protokoll, Kundennummer am Mandanten (Migration), Mandant anlegen, Einladung neu senden | `POST /mandanten`, `POST /mandanten/{kn}/einladung` | alles; „Gewonnen“ im CRM legt den Mandanten an |
| 2 | **P-4** Zustand lesen | Mandant lesen, Änderungen seit Zeitpunkt | `GET /mandanten/{kn}`, `GET /aenderungen` | Mandantenstatus am Kunden, Bestandsträger, Abgleich |
| 3 | **P-2** UE-Summe | Summe je Standort, Paket und Monat, Nachträge und Stornos getrennt; **Kurs-UE ins UE-Journal buchen** | `GET /mandanten/{kn}/nutzung/{monat}` | Monatsrechnung |
| 4 | **P-5** Nur lesen | neuer Zustand `nur_lesen` mit Grund | `PUT /mandanten/{kn}/einschraenkung` | Mahnung, Vertragsende |
| 5 | **P-6** Wechselregel | Upgrade sofort, Downgrade mit Frist, Laufzeitende des Jahresvertrags | `POST /mandanten/{kn}/paketwechsel`, `PUT /mandanten/{kn}/laufzeit` | Paketwechsel am Abo |
| 6 | **P-8** Was ist neu, Aktualisierung | Einträge und Zeitfenster aus dem Backoffice | `GET /funktionen`, `POST /neuigkeiten`, `POST /neuigkeiten/{schluessel}/{aktion}`, `PUT`/`DELETE /wartung` | App Control |
| 7 | **P-11** Pakete, Einstellungen, KI | Pakete, Plattform-Einstellungen, Smart, Anweisungen, Smart je Träger, KI-Übersicht, Meldungen, Rückmeldungen | `/pakete`, `/einstellungen/{schluessel}`, `/ki…`, `/mandanten/{kn}/ki` | App Control |
| 8 | **P-9** Rechnungen im Produkt | gebuchte Rechnung als PDF ablegen, Anzeige für die Geschäftsführung des Trägers | `PUT /mandanten/{kn}/rechnungen/{nummer}`, `GET /mandanten/{kn}/rechnungen` | Ablage (1. Quartal 2027) |

Nicht Teil der Schnittstelle: P-3 (Stufen der Betreiberkonten, nur Plattform), P-7 (Hilfe-Formular an support@, läuft per E-Mail), P-10 (Plattform verkleinern, nach Februar 2027).

**Entfallen:** P-12 (Trägerakte, Löschprobelauf, Betreiberkonten aus dem Backoffice). Entscheidung vom 5.12.2026: App Control enthält nur Pakete, Nutzung, „Was ist neu?“, geplante Aktualisierung und KI. Träger entstehen über das CRM („Gewonnen“), Benutzer und Rechte regelt Frappe. Der Entwurf `docs/umsetzung/pakete/P-12.md` (PR 1419 in `nomicon_academy`) wird nicht umgesetzt.

**Achtung bei P-11.** Der Entwurf der Auftragsdatei (PR 1417) ist in drei Punkten älter als der Vertrag. Es gilt der Vertrag:

- Die KI-Übersicht, die Meldungen und die Rückmeldungen gehören jetzt dazu (`/ki/nutzung`, `/ki/meldungen…`, `/ki/rueckmeldungen…`, Recht `ki.lesen` bzw. `ki.pflegen`). Im Entwurf steht noch, sie blieben in der Plattform.
- Die Plattform-Einstellungen `plans.change_on`, `mail.blocked_domains`, `startseite.wetter` (und mit dem nächsten Stand `platform.maintenance_lead_hours`) kommen über `GET`/`PUT /einstellungen/{schluessel}` dazu.
- Das Protokoll nennt die handelnde Person aus dem Kopf `X-Betreiber` (siehe Abschnitt 3), nicht nur das Dienstkonto.

---

## 3. Regeln für jeden Aufruf

### Anmeldung: Dienstkonto

- Kopf `Authorization: Bearer <Schlüssel>`. Es gibt genau ein Dienstkonto je Umgebung. Der Schlüssel ist lang und zufällig; in der Plattform nur als Prüfsumme speichern.
- Nur von der Adresse des Backoffice-Servers (Freigabeliste in der Plattform; Test: `78.18.7.92`). Ein Aufruf von woanders ergibt 403.
- Kein Schlüssel oder falscher Schlüssel: 401 `nicht_angemeldet`. Fehlendes Recht: 403.
- Das Dienstkonto ist kein Betreiberkonto. Es hat keine Sitzung, kein Passwort, keinen zweiten Faktor und keine Oberfläche. Die heutigen Dienste verlangen eine Betreibersitzung (`requirePlatformRight`); P-1 muss für das Dienstkonto einen eigenen Kontext schaffen, statt eine Sitzung vorzutäuschen.
- Schlüssel austauschen muss ohne Ausfall gehen: Vorschlag zwei gültige Schlüssel für eine Übergangszeit, dann den alten löschen.

### Rechte des Dienstkontos

Standardmäßig verweigert. Jedes Recht einzeln abschaltbar, ohne die anderen zu berühren:

| Recht | Aufrufe |
| --- | --- |
| `mandant.anlegen` | `POST /mandanten`, `POST /mandanten/{kn}/einladung` |
| `mandant.lesen` | `GET /mandanten/{kn}`, `GET /aenderungen`, `GET /mandanten/{kn}/nutzung/{monat}`, `GET /mandanten/{kn}/rechnungen` |
| `paket.wechsel` | `POST /mandanten/{kn}/paketwechsel`, `PUT /mandanten/{kn}/laufzeit` |
| `mandant.einschraenken` | `PUT /mandanten/{kn}/einschraenkung` |
| `rechnung.ablegen` | `PUT /mandanten/{kn}/rechnungen/{nummer}` |
| `neuigkeiten.pflegen` | `GET /funktionen`, `POST /neuigkeiten`, `POST /neuigkeiten/{schluessel}/{aktion}` |
| `wartung.pflegen` | `PUT /wartung`, `DELETE /wartung` |
| `pakete.pflegen` | `GET`/`PUT /pakete`, `GET`/`PUT /einstellungen/{schluessel}` |
| `ki.pflegen` | `GET`/`PUT /ki`, `POST /ki/verbindung-testen`, `/ki/anweisungen…`, `GET`/`PUT /mandanten/{kn}/ki`, schreibende Aufrufe unter `/ki/meldungen` und `/ki/rueckmeldungen` |
| `ki.lesen` | `GET /ki/nutzung`, `GET /ki/meldungen`, `GET /ki/rueckmeldungen` |

Ein Löschen von Mandanten, Zugängen oder Daten gibt es über das Dienstkonto nicht.

### Köpfe

| Kopf | Inhalt | Was die Plattform damit tut |
| --- | --- | --- |
| `Authorization` | `Bearer <Schlüssel>` | Anmeldung |
| `X-Betreiber` | angemeldete Person im Backoffice, als E-Mail-Adresse eines Frappe-Nutzers. Bei Läufen des Planers steht dort `Administrator`. | nur ins Protokoll schreiben. Es gibt dafür kein Konto in der Plattform und keine Prüfung gegen Betreiberkonten. Die handelnde Person kommt nie aus dem Körper. Fehlt der Kopf bei einem schreibenden Aufruf unter `/ki…`: 400 `betreiber_fehlt`. |
| `Idempotency-Key` | zufällige Kennung | annehmen und, wenn möglich, als zusätzlichen Schutz gegen doppelte Ausführung nutzen. Das Backoffice verlässt sich nicht darauf: Die Warteschlange sendet ihn heute nicht, die Wiederholbarkeit hängt am Inhalt (siehe unten). |
| `Content-Type`, `Accept` | `application/json` | |

### Formate

- Körper und Antworten in JSON, UTF-8.
- Mandant wird immer über die **Kundennummer** angesprochen (`{kn}` im Pfad), nie über die interne ID der Plattform. Die Kundennummer ist die Debitorennummer aus dem Backoffice: fünf Ziffern von `10000` bis `69999`, ohne „KD-“ davor (der Kunde heißt im Backoffice `KD-12345`, im Vertrag nur `12345`). Muster im Vertrag: `^[A-Za-z0-9._-]{1,40}$`; der Simulator nutzt `SIM-00001` usw.
- Unterrichtseinheiten als Zeichenkette mit genau zwei Nachkommastellen: `"12.25"`, Storno negativ `"-1.50"`. Nie als Gleitkommazahl.
- Geld als Zeichenkette mit zwei Nachkommastellen (`"119.00"`), Gutschrift negativ.
- Zeitpunkte in ISO 8601 mit Zeitzone (`2026-12-05T23:34:34Z`). Tage als `YYYY-MM-DD` in Ortszeit `Europe/Berlin`. Monate als `YYYY-MM`.
- Paketnamen: `basic`, `premium`, `ultra` = Stufen `STANDARD`, `PREMIUM`, `ULTRA` der Plattform.
- Fehler immer als `{"fehler": "<kennung>", "meldung": "<Text für Menschen>"}`. Die Kennungen stehen im Anhang. Die Meldung zeigt das Backoffice teils direkt an: deutsch und ohne interne Details.

### Wiederholbarkeit

Jeder schreibende Aufruf muss sich gefahrlos wiederholen lassen, denn das Backoffice wiederholt nach jeder Störung oder verlorenen Antwort.

- Gleicher Aufruf mit gleichen Daten: gleiches Ergebnis, nichts doppelt (bei `POST /mandanten` dann 200 statt 201).
- Gleiche Kundennummer mit anderen Daten: 409 `daten_abweichend`.
- Pflege-Aufrufe mit `stand` (Pakete, Einstellungen, KI, Anweisungen, Rückmeldungen mit `version`): veralteter Stand ergibt 409 `stand_veraltet`, **außer** der gesandte Inhalt ist schon der geltende. Dann 200 ohne neuen Eintrag. Erst diese Prüfung, dann die Prüfung des Stands.
- Zustandswechsel (Neuigkeit veröffentlichen, Rückmeldung bearbeiten): Ist der Zielzustand schon erreicht, 200.
- Rechnung ablegen: gleiche Nummer mit gleicher Prüfsumme ergibt 200; gleiche Nummer mit anderem PDF 409 `rechnung_unveraenderlich`.

### Fehlerverhalten des Backoffice

So reagiert das Backoffice auf Antworten der Plattform (`tc_backoffice/produkt.py`). Bitte die Statuscodes genau so verwenden, sonst wiederholt es zu viel oder zu wenig.

| Antwort | Bedeutung für das Backoffice |
| --- | --- |
| 2xx | erledigt; die Antwort wird übernommen (z. B. `mandant_id`, bestätigter `stand`). |
| 400, 404, 409, 422 | **endgültig**: Der Auftrag geht auf „Fehler“, es gibt eine Meldung im Team-Chat (Raven), ein Mensch schaut nach. Keine Wiederholung. |
| 401, 403 | **nicht endgültig**: Der Auftrag bleibt offen und wird weiter versucht. Die Technik bekommt höchstens einmal je Stunde eine Meldung. Hintergrund: Ein falscher oder gesperrter Schlüssel oder eine fehlende Freigabe der Adresse ist ein Fehler der Einrichtung, nicht des Auftrags. Nach der Korrektur läuft alles von selbst weiter. |
| 425 | nur bei `nutzung`: Monat ist noch nicht abgelaufen. |
| 429 | zu viele Aufrufe (nur bei „nur lesen“), mit `Retry-After`; wird wiederholt. |
| 5xx, Zeitüberschreitung, keine Verbindung | wird wiederholt. |

Fehler sollen einen JSON-Körper mit `fehler` (Kennung) haben. Ein 404, 405 oder 501 ohne diesen Körper (etwa die Seite „nicht gefunden“ der Plattform) liest das Backoffice als „Schnittstelle gibt es noch nicht“. Die Seiten in App Control zeigen dann „Produkt nicht verbunden“ mit dem Grund. Dasselbe gilt bei ausgeschaltetem Schalter, fehlender Adresse, fehlendem Schlüssel, keiner Verbindung und 401/403.

Wiederholung: nach 1, 5, 15, 60, 240 und 720 Minuten, danach „Fehler“ mit Meldung. Zeitlimit je Aufruf 20 Sekunden. Aufträge derselben Art und derselben Kundennummer laufen streng nacheinander. Jeder Aufruf steht im Backoffice im „TC Schnittstellenprotokoll“ (Methode, Pfad, Status, Dauer, Fehlerkennung, ohne Inhalt).

### Protokoll in der Plattform

Jeder Aufruf des Dienstkontos ins Protokoll der Plattform: Zeitpunkt, Aufruf, Kundennummer, Ergebnis, `X-Betreiber`. Nie Schlüssel (weder Dienstkonto noch Schlüssel des Sprachmodells aus `PUT /ki`), nie PDF-Inhalte, nie Fragen und Antworten aus Smart. Auffälliges (viele 401/403, viele „nur lesen“ in kurzer Zeit) soll in der Plattform eine Meldung an die Betreiber auslösen.

---

## 4. Die Aufrufe im Einzelnen

Genaue Felder, Pflichtangaben und Antworten: im Vertrag. Hier steht, **wann** das Backoffice den Aufruf absetzt und **worauf** es ankommt.

### Mandanten (P-1, P-4)

| Aufruf | Wann | Worauf es ankommt |
| --- | --- | --- |
| `POST /mandanten` | Deal im CRM auf „Gewonnen“ (über die Warteschlange). | Legt Mandant und Einladung der Einrichtung an, wie das Fenster „Träger anlegen“. Pflicht: `kundennummer`, `kurzname` (`^[a-z0-9][a-z0-9-]{2,39}$`, vergeben: 409 `kurzname_vergeben`), `name`, `paket`, `weg` (`manuell` oder `azav_pilot`), `einrichtung` (Name, E-Mail). Optional: `laufzeit_ende`, `hauptsitz` (Straße, PLZ, Ort, E-Mail, Telefon → `headOffice`), `rechtliches` (nur mit `hauptsitz`, sonst 422; `vertretungsberechtigt` → `representatives`). Gleicher Name wie ein anderer Mandant: Die Plattform fragt heute nach (`allowDuplicateName`). Das Dienstkonto kann nicht nachfragen; Vorschlag: annehmen, denn die Kundennummer unterscheidet. Antwort `Mandant` mit `mandant_id`; das Backoffice speichert sie am Kunden. |
| `POST /mandanten/{kn}/einladung` | Knopf „Einladung neu senden“ am Kunden. | Nur solange die Einladung offen ist, sonst 409 `einladung_angenommen`. |
| `GET /mandanten/{kn}` | Beim Öffnen eines Kunden im Backoffice und bei der Übernahme von Bestandsträgern. | Antwort `Mandant`: Zustand (`aktiv`, `nur_lesen`, `gesperrt`, `test`) mit Grund, Einrichtungsstand, Einladung, erste UE, Paket mit `seit` und `naechstes`, Laufzeitende, Zahlen, Standorte (mit stabiler `id`), `geaendert_am`. |
| `GET /aenderungen?seit=…` | Alle fünf Minuten mit dem `bis` der letzten Antwort; einmal täglich ohne `seit` (alle Mandanten). | Muss **lückenlos** sein: `geaendert_am` ändert sich mit jedem Feld der Antwort, auch mit Zahlen, Standorten, Einrichtungsstand, Einladung, erster UE und einem Paket, das an seinem Stichtag zu gelten beginnt. `bis` ist höchstens der Beginn des Aufrufs; was danach festgeschrieben wird, trägt ein `geaendert_am >= bis`. Ein Mandant ohne Kundennummer erscheint nicht. Kein Blättern: alle in einer Antwort (das Backoffice ist mit 1.000 Mandanten je Lauf getestet). |

### UE für die Rechnung (P-2)

| Aufruf | Wann | Worauf es ankommt |
| --- | --- | --- |
| `GET /mandanten/{kn}/nutzung/{monat}` | Monatslauf ab dem 2. Werktag des Folgemonats, je Kunde einmal. | Siehe Abschnitt 5. Laufender Monat: 425 `monat_offen`. Die Antwort eines abgelaufenen Monats darf sich nie mehr ändern; das Backoffice holt sie genau einmal und ersetzt eine gespeicherte Meldung nie. Spätere Buchungen und Stornos erscheinen als `nachtraege` im Monat ihrer Erfassung. |

### Nur lesen, Paketwechsel, Laufzeit (P-5, P-6)

| Aufruf | Wann | Worauf es ankommt |
| --- | --- | --- |
| `PUT /mandanten/{kn}/einschraenkung` | Nach der 2. Mahnung und Freigabe durch einen Gründer (`grund: zahlungsverzug`); nach dem Vertragsende automatisch (`grund: vertragsende`); Aufheben nach Zahlung. | `nur_lesen`: Der Träger sieht und exportiert alles, ändert nichts. Vertragsende hat Vorrang: Aufheben mit `zahlungsverzug` bei Grund `vertragsende` ergibt 409 `grund_vertragsende`. Ratenbegrenzung je Stunde (429 mit `Retry-After`). |
| `POST /mandanten/{kn}/paketwechsel` | Paketwunsch am Abo. | Die Plattform rechnet die Regel, das Backoffice übernimmt `ab` aus der Antwort: Upgrade ab dem Tag des Eingangs. Downgrade frühestens einen Monat nach Eingang, wirksam zum 16. oder zum 1. (Eingang 10.3. oder 15.3. → ab 16.4.; Eingang 20.3. → ab 1.5.). Im Jahresvertrag frühestens am Tag nach dem Laufzeitende, dann `vorgemerkt: true`. Dieselben Beispiele stehen als Test im Simulator. |
| `PUT /mandanten/{kn}/laufzeit` | Abschluss oder Verlängerung eines Jahresvertrags, stündlicher Abgleich. | `null` bei Monatsvertrag. |

### Was ist neu, Aktualisierung (P-8)

| Aufruf | Worauf es ankommt |
| --- | --- |
| `GET /funktionen` | Funktionsschlüssel und Namen für das Feld „Nur bei Funktion“. |
| `POST /neuigkeiten` | `schluessel` ist die Nummer des Eintrags im Backoffice. Die Plattform muss ihn an ihrem Eintrag speichern (heute nur `uuid`). Gleicher Schlüssel ändert den Entwurf; kein Entwurf mehr: 409. `art`: `neu`, `verbessert`, `behoben`. Titel einzeilig, ohne Steuerzeichen und E-Mail-Adressen. |
| `POST /neuigkeiten/{schluessel}/{aktion}` | `veroeffentlichen`, `zurueckziehen`; mit dem nächsten Stand des Vertrags auch `entwurf` (aus „zurückgezogen“ zurück zum Entwurf, wie in der Plattform). Zielzustand schon erreicht: 200. |
| `PUT /wartung`, `DELETE /wartung` | Genau ein Zeitfenster, ein neues ersetzt das alte. Anlass immer `update`, höchstens 24 Stunden, Hinweis höchstens 200 Zeichen ohne E-Mail und Telefonnummer. Optional `vorlauf_stunden` (1 bis 168) = `platform.maintenance_lead_hours`. |

### Pakete, Einstellungen, KI (P-11)

| Aufruf | Worauf es ankommt |
| --- | --- |
| `GET`/`PUT /pakete` | Immer alle drei Pakete. `ab`: `sofort` oder `monatserster`. Optional `grundfunktionen`: Welche Funktionen fest in jedem Paket stehen (neu: Plattform-Einstellung `plans.base_features` statt der Konstante `FIXED_PLAN_BASE`). basic ⊆ premium ⊆ ultra, sonst 422 `paket_reihenfolge`. Abbildung auf `listFixedPlans`, `updatePlan`, `saveFixedPlans`: siehe P-11. |
| `GET`/`PUT /einstellungen/{schluessel}` | `plans.change_on`, `mail.blocked_domains`, `startseite.wetter`, demnächst `platform.maintenance_lead_hours`. Mit `stand` (0 = Voreinstellung). |
| `GET`/`PUT /ki` | Einstellungen von Smart. Neuer Schlüssel des Sprachmodells nur hinein (`schluessel_neu.smart`, `schluessel_neu.pruefstand`), nie heraus; Antworten nennen nur `gesetzt` und die letzten Zeichen. |
| `POST /ki/verbindung-testen` | Probe mit dem hinterlegten Schlüssel; immer 200, mit `ok` oder `grund`. |
| `/ki/anweisungen`, `…/pruefung`, `…/rueckfall` | Fassungen der Anweisungen an Smart. Veröffentlichen nur mit grünem Prüfstand (422 `pruefstand_nicht_gruen`). `pruefung` bewertet vorab, je Ziel mit Ist und Soll. |
| `GET`/`PUT /mandanten/{kn}/ki` | Smart je Träger an oder aus, eigenes Modell (`null` = wie für alle). |
| `GET /ki/nutzung` | KI-Übersicht: Anfragen, Kosten in Mikro-US-Dollar, Websuchen, Monat und Vormonat, je Träger mit Kundennummer, Verlauf 14 Tage. |
| `GET /ki/meldungen`, `POST …/{id}/erledigt` | Gemeldete Antworten. Keine Namen oder Kennungen von Personen beim Träger. |
| `GET /ki/rueckmeldungen`, `POST …/{id}/bearbeiten`, `…/loeschen`, `POST …/paket` | Rückmeldungen mit `version`; Zustandswechsel wie in der Plattform. Der nächste Stand des Vertrags (tc_backoffice PR 74, noch offen) passt Priorität (1 bis 3), Löschen (mit `version` statt Grund) und „Als Paket ausgeben“ (Markdown) an die Plattform an. Bitte vor dem Bau den dann aktuellen Vertrag lesen. |

### Rechnungen (P-9)

| Aufruf | Worauf es ankommt |
| --- | --- |
| `PUT /mandanten/{kn}/rechnungen/{nummer}` | Nach dem Buchen einer Rechnung oder Rechnungskorrektur, auch täglich nachholend. PDF als Base64, höchstens 5 MB, beginnt mit `%PDF`, `sha256` muss stimmen. Eine gebuchte Rechnung ändert sich nie. Rechnungsnummern: `RE-JJ-######`, Korrekturen `RK-JJ-######`. |
| `GET /mandanten/{kn}/rechnungen` | Liste ohne PDF, für die Anzeige in der Plattform; das Backoffice nutzt sie nicht. |

---

## 5. Fachregeln, die über Geld entscheiden

### UE-Summe (P-2)

Die Rechnung jedes Trägers ist Grundgebühr plus UE mal Preis je Paket. Die UE kommen nur aus diesem Aufruf. Ein Fehler hier ist ein Fehler auf jeder Rechnung.

- **Quelle:** UE-Journal `ue_entries` (Migration `018_coaching.sql`). Buchungen (`BOOKING`) minus Gegenbuchungen (`REVERSAL`), Menge `units_hundredths` (Hundertstel), als Zeichenkette mit zwei Nachkommastellen ausgeben. Cent-genau: keine Gleitkommazahlen auf dem Weg.
- **Zuordnung zum Monat:** nach dem Zeitpunkt der Erfassung (`created_at`, umgerechnet in `Europe/Berlin`), nicht nach Leistungstag. Nur so bleibt ein abgerechneter Monat unverändert.
- **Nachträge und Stornos:** Eine Buchung oder Gegenbuchung, die im abgefragten Monat erfasst wurde, deren Leistungstag aber in einem früheren Monat liegt, steht unter `nachtraege` mit `leistungsmonat`. Das Backoffice bucht sie als eigene Zeile gegen die Rechnung jenes Monats.
- **Zeilen:** je Standort (aus der Teilnahme) und Paket (das am Leistungstag gültige Paket des Trägers).
- **Nicht zählen:** Quelle `migration` (übernommene UE), Testträger, Einträge mit `billable = false` („nicht abrechenbar“, entschieden 5.12.2026).
- **Kurse zählen mit** (entschieden 5.12.2026). Heute buchen nur Coaching-Sitzungen und Handbuchungen ins UE-Journal (`source`: `coaching_session`, `manual`, `migration`). Unterricht in Kursen erzeugt keine Einträge. P-2 muss Kurs-UE ins UE-Journal buchen (neue Quelle, Migration nach R19-M), sonst sind die Rechnungen zu niedrig.
- **Unveränderlich:** Die Antwort für einen abgelaufenen Monat ändert sich nie mehr. Alles Spätere erscheint als Nachtrag in einem späteren Monat.

### Paket am Tag der UE

Das Backoffice rechnet je Zeile mit dem Preis des Pakets dieser Zeile. Deshalb muss das Paket in der Nutzung dasselbe sein, das `GET /mandanten/{kn}` zu diesem Tag gemeldet hat (`paket.seit`, `paket.naechstes`). Wechselregel und Stichtage rechnet nur die Plattform (P-6); das Backoffice übernimmt `ab` aus der Antwort.

### Nur lesen

„Nur lesen“ ist ein eigener Zustand neben `aktiv`, `gesperrt` und `test`, mit Grund `zahlungsverzug` oder `vertragsende`. Er sperrt Änderungen, nicht das Lesen und nicht den Export.

---

## 6. Kundennummer und Bestandsträger

Der Mandant braucht ein neues Feld **Kundennummer** (eindeutig, Migration in P-1). Neue Mandanten bekommen sie mit `POST /mandanten`. Für die Träger, die es heute schon gibt, gilt:

1. Die Plattform braucht einen Weg, einem vorhandenen Mandanten eine Kundennummer zu geben (Vorschlag: Feld in der Trägerakte für Betreiber, nur setzbar, solange leer; oder ein einmaliges Skript mit Protokoll).
2. Nummern aus dem Bereich `10000` bis `69999`. Das Backoffice zieht neue Nummern zufällig aus den Nummern, die **es selbst** noch nicht vergeben hat. Damit es nicht zu Überschneidungen kommt: die Nummern der Bestandsträger mit Leo abstimmen und den Bestand sofort danach ins Backoffice übernehmen, vor dem nächsten „Gewonnen“.
3. Testmandanten bekommen keine Kundennummer im Debitorenbereich; das Backoffice übernimmt Mandanten im Zustand `test` ohnehin nicht.
4. Sobald `GET /aenderungen` die Mandanten mit Kundennummer liefert, legt die Geschäftsführung im Backoffice mit einem Knopf je Mandant Kunde und Abo an („Bestandsträger übernehmen“, `tc_backoffice/bestand.py`). Ein zweiter Lauf legt nichts doppelt an. Ablauf: [`docs/BETRIEB.md`](BETRIEB.md), Abschnitt zu den Bestandsträgern.

---

## 7. Testen

### Gegen den Simulator (ohne Backoffice)

Der Simulator ist eine einzige Python-Datei ohne Abhängigkeiten außer der Standardbibliothek. Er beantwortet jeden Aufruf des Vertrags mit Beispieldaten und weist ab, was die Plattform abweisen soll.

```sh
git clone https://github.com/LeleNiet/tc_backoffice.git && cd tc_backoffice
SIM_PORT=8099 python3 simulatoren/produkt/produkt_sim.py
# anderes Fenster:
curl -s -H 'Authorization: Bearer sim-schluessel' http://localhost:8099/api/betreiber/v1/aenderungen
```

Stellschrauben: `SIM_SCHLUESSEL` (Vorgabe `sim-schluessel`), `SIM_MANDANTEN` (Zahl der Beispielträger, Vorgabe 3), `SIM_NUR_LESEN_JE_STUNDE` (Vorgabe 20).

Die Fälle, die Ihre Umsetzung bestehen muss, stehen als Tests in:

- `simulatoren/produkt/test_produkt_sim.py`: Verhalten je Aufruf (Wiederholung, Abweichung, Wechselregel mit den Beispielen oben, Nutzung mit Nachträgen, „nur lesen“ mit Vorrang Vertragsende, Pakete, KI, Anweisungen).
- `simulatoren/produkt/test_vertrag.py`: Jeder Aufruf des Vertrags antwortet in der Form des Vertrags; jeder Aufruf, den das Backoffice absetzt, steht im Vertrag; kein Aufruf des Vertrags bleibt ungenutzt.

Beides läuft mit `make sim-test` (braucht nur Python 3 und PyYAML; 33 Tests, Stand 6.12.2026 grün).

**Empfehlung:** Die Fälle aus `test_produkt_sim.py` als Tests in `nomicon_academy` nachbauen (Vitest gegen die neuen Routen, PGlite). Ein Lauf des Vertragstests gegen eine echte Plattform-Instanz gibt es heute nicht; er prüft nur den Simulator.

### Gegen die Testumgebung des Backoffice

Siehe Abschnitt 8. Dort spielt man den ganzen Weg durch: Deal auf „Gewonnen“ → Mandant im Testportal → UE erfassen → Monatslauf → Rechnung (nur an Testadressen).

---

## 8. Inbetriebnahme auf der Testumgebung

Voraussetzung: P-1 und P-4 laufen auf dem Testportal (`test.traeger-complete.de`).

| Schritt | Wer | Was |
| --- | --- | --- |
| 1 | Simon | Dienstkonto im Testportal anlegen, Schlüssel erzeugen. Rechte zunächst nur `mandant.anlegen` und `mandant.lesen`, später die übrigen. |
| 2 | Simon | Schlüssel in 1Password, Tresor **„TC Backoffice“**, als neuen Eintrag ablegen (Vorschlag: „Produkt Dienstkonto Test“). Nicht per Chat, Mail oder Ticket weitergeben. |
| 3 | Simon | Im Testportal nur die Adresse des Backoffice-Testservers freigeben: IPv4 `78.18.7.92`. Geht der Server per IPv6 hinaus, auch dessen IPv6-Netz; Leo nennt es aus der Hetzner-Konsole. |
| 4 | Leo / Claude | Auf `test-office`: Schlüssel aus dem Tresor in `/etc/tc-backoffice/geheimnisse/produkt_schluessel` (nur root lesbar), Container neu starten. Der Schlüssel liegt nie in der Datenbank und nie im Repository. |
| 5 | Leo / Claude | In den **TC Einstellungen** des Backoffice: „Adresse der Schnittstelle des Produkts“ = `https://test.traeger-complete.de/api/betreiber/v1`; „Adresse eines Mandanten in der Plattform“ = Adresse der Trägerakte im Testportal mit `{mandant_id}` (siehe offene Punkte); dann den Schalter „Schnittstelle zum Produkt“ einschalten. |
| 6 | beide | Probe: Im **TC Schnittstellenprotokoll** muss nach höchstens fünf Minuten ein `GET /aenderungen` mit 200 stehen. Ein 401 oder 403 heißt: Schlüssel oder Freigabe der Adresse prüfen; die Aufträge laufen nach der Korrektur von selbst weiter. |
| 7 | beide | Bestandsträger des Testportals mit Kundennummer versehen und im Backoffice übernehmen (Abschnitt 6). |
| 8 | beide | Ablauf von Anfang bis Ende: Deal im CRM bis „Gewonnen“, Mandant erscheint im Testportal, Einladung kommt an (Testadresse), Einrichtung, UE erfassen (Coaching **und** Kurs), Paketwechsel, Kündigung. Danach Monatsprobelauf nach `docs/BETRIEB.md` mit dem Bericht `tc_backoffice.probelauf.bericht`. |

Sobald P-11 im Testportal steht: Rechte `pakete.pflegen`, `ki.pflegen`, `ki.lesen` dazugeben. Beim ersten Öffnen liest das Backoffice den Stand der Plattform (Pakete, KI, Einstellungen) und überschreibt ihn nicht. Danach stündlich, damit Änderungen über den Notweg in der Plattform sichtbar werden.

Wo man im Backoffice nachsieht:

- **TC Produktauftrag**: jeder schreibende Auftrag mit Zustand (Offen, Erledigt, Fehler), Versuchen, letztem Fehler und Knopf „Erneut versuchen“.
- **TC Schnittstellenprotokoll**: jeder Aufruf mit Status und Dauer.
- **TC Mandantenstatus**: was das Backoffice zuletzt von jedem Mandanten gelesen hat.
- Meldungen bei endgültigem Fehler und bei 401/403 im Team-Chat (Raven).

---

## 9. Produktion

Folgt, wenn der Testbetrieb einen Monat ohne Handarbeit gelaufen ist.

- Backoffice: `office.traeger-complete.de`, Server `tc-backoffice` (noch nicht eingerichtet; die IP steht dann im Tresor „TC Backoffice“).
- Plattform: `https://app.traeger-complete.de/api/betreiber/v1`.
- Eigenes Dienstkonto mit eigenem Schlüssel (Vorschlag Eintrag „Produkt Dienstkonto Produktion“ im selben Tresor). Der Schlüssel der Produktion liegt nie auf dem Testserver, der Testschlüssel nie auf der Produktion.
- Freigabe nur für die Adresse von `tc-backoffice`.
- Auslieferung der Plattform wie gewohnt nach RUNBOOK (Simons Ja je Auslieferung). Auf Seite des Backoffice wird erst eingeschaltet, wenn die Plattform-Seite in Produktion ist.
- Reihenfolge der Freischaltung: erst lesen (`mandant.lesen`), Bestandsträger übernehmen, dann anlegen und die übrigen Rechte.

---

## 10. Geheimnisse

- Alle Zugänge zum Backoffice und zur Anbindung liegen in 1Password, Tresor **„TC Backoffice“** (Leo und Simon haben Zugriff). Neue Zugänge dort ablegen.
- Keine Schlüssel in Code, Commits, Tickets, Chat, Protokollen oder Bildschirmfotos.
- Der Schlüssel des Sprachmodells für Smart wird im Backoffice eingetragen, geht einmal per `PUT /ki` an die Plattform und wird im Backoffice danach sofort gelöscht. Die Plattform gibt ihn nie zurück.

---

## 11. Wenn sich der Vertrag ändern muss

Ein Feld, ein Statuscode oder ein Aufruf soll anders sein? Gerne, aber immer an einer Stelle:

1. Änderung als PR in `tc_backoffice`: Vertrag (`docs/schnittstelle/produkt.openapi.yaml`), Simulator (`simulatoren/produkt/`) und Vertragstest (`test_vertrag.py`) zusammen. Der Vertragstest wird rot, wenn eins davon fehlt.
2. Den Code des Backoffice, der den Aufruf nutzt, im selben PR anpassen.
3. Erst danach in der Plattform bauen.

Ansprechpartner für das Backoffice: Leo.

---

## 12. Offene Punkte

| Punkt | Stand | Wer |
| --- | --- | --- |
| Adresse der Trägerakte für den Knopf „Mandant öffnen“ im Testportal | Unklar, seit `test-office.traeger-complete.de` auf das neue Backoffice zeigt (die alte Plattform-Verwaltung lief dort unter `/plattform`). Produktion vorbelegt mit `https://app.traeger-complete.de/plattform/mandanten/{mandant_id}`. Bitte die richtigen Adressen für Test und Produktion nennen. | Simon |
| Gleicher Name bei anderer Kundennummer | Vorschlag: annehmen, die Kundennummer unterscheidet. | Simon entscheidet in P-1 |
| Kundennummern der Bestandsträger | Vergabe abstimmen (Abschnitt 6). | Simon, Leo |
| Kurs-UE im UE-Journal | Entschieden: zählen mit. Umsetzung in P-2. | Simon |
| Nächster Stand des Vertrags | tc_backoffice PR 74 (offen): Neuigkeit `entwurf`, Einstellung `platform.maintenance_lead_hours`, Rückmeldungen wie in der Plattform, `modellwechsel` in `PUT /ki`. | Backoffice |
| Firmendaten für die Rechnung | **offen.** Anschrift, USt-IdNr., Steuernummer, IBAN, Gläubiger-ID, Ansprechperson stehen als Platzhalter in den TC Einstellungen. Ohne sie keine echte Rechnung. Für die Anbindung nicht nötig. | Leo |
| Bank | **offen.** Lastschrift und Zahlungsabgleich sind nur für Revolut gebaut, Qonto nicht. Für die Anbindung nicht nötig. | Leo |
| Grundgebühr | **offen.** Wird noch berechnet, steht auf 0,00 €. Für die Anbindung nicht nötig. | Leo |
| Postfach für den Rechnungsversand | Erst in der Produktion; der Testserver versendet nur von einer Testadresse an Testadressen. | Leo |

---

## 13. Anhang: Fehlerkennungen

Kennungen aus Vertrag und Simulator (einschließlich des nächsten Stands aus PR 74). Neue Kennungen bitte zuerst in den Vertrag (Abschnitt 11).

| Status | Kennung | Wann |
| --- | --- | --- |
| 400 | `betreiber_fehlt` | schreibender Aufruf unter `/ki…` ohne `X-Betreiber` |
| 401 | `nicht_angemeldet` | Schlüssel fehlt oder ist falsch |
| 403 | – | Recht fehlt oder fremde Adresse |
| 404 | `nicht_gefunden` | unbekannte Kundennummer, Eintrag, Fassung |
| 409 | `daten_abweichend` | gleiche Kundennummer, andere Daten |
| 409 | `kurzname_vergeben` | Kurzname gehört einem anderen Mandanten |
| 409 | `einladung_angenommen` | Einladung neu senden nach Annahme |
| 409 | `grund_vertragsende` | Aufheben wegen Zahlung bei Vertragsende |
| 409 | `nicht_entwurf`, `nicht_zurueckgezogen`, `falscher_zustand` | unzulässiger Zustandswechsel |
| 409 | `rechnung_unveraenderlich` | gleiche Rechnungsnummer, anderes PDF |
| 409 | `stand_veraltet` | gelesener `stand` oder `version` ist überholt |
| 409 | `ki_schluessel_fehlt`, `ki_bedrock_zugang_fehlt` | Smart einschalten ohne Zugang |
| 422 | `ungueltig` | Eingabe verletzt den Vertrag |
| 422 | `paket_reihenfolge`, `funktion_unbekannt`, `grundfunktion_im_paket` | Pakete |
| 422 | `ki_bedrock_region`, `ki_bedrock_modell`, `ki_schluessel_ungueltig`, `fachquelle_ungueltig` | Smart |
| 422 | `pruefstand_nicht_gruen` | Anweisung ohne grünen Prüfstand |
| 425 | `monat_offen` | Nutzung des laufenden Monats |
| 429 | `zu_viele` | zu viele „nur lesen“ je Stunde, mit `Retry-After` |
| 503 | `stoerung` | vorübergehend; wird wiederholt |
