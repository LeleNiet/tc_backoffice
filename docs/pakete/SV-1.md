# SV-1 – Schnittstellenvertrag Produkt

| Feld | Wert |
| --- | --- |
| Stufe | 0 Fundament |
| Bis | 9.12.2026 |
| Hängt ab von | BO-00 |
| Externe Abhängigkeit | Abstimmung mit dem Orchestrator des Produkts |
| Zweig | `claude/c-sv-1` |
| Prüfung | Sonnet 5.5 (`pruefer-code`) + Sicherheitsprüfung |

## Ziel

Backoffice und Produkt bauen gegen denselben, festen Vertrag; bis zur Lieferung im Produkt gibt es einen Simulator.

## Umfang

- OpenAPI-Beschreibung `docs/schnittstelle/produkt.openapi.yaml` für die sechs Rechte des Dienstkontos
- Aufrufe: Mandant anlegen, Paketwechsel anfragen, Laufzeitende übergeben, nur lesen setzen und aufheben (mit Grund), Änderungen seit Zeitpunkt, Zustand eines Mandanten, Standorte, Nutzung je Monat mit Nachträgen und Stornos, Was ist neu, geplante Aktualisierung, Funktionsschlüssel
- Wiederholbarkeit über die Kundennummer, Fehlerfälle, Ratenbegrenzung, Protokoll
- Simulator unter `simulatoren/produkt/`, Dienst im Profil `simulatoren` der Compose-Datei

## Quelle (nur diese Abschnitte lesen)

- `docs/BACKOFFICE_PLAN.md` Aufbau, Z. 38–58
- `docs/BACKOFFICE_PLAN.md` Arbeit im Produkt, Z. 347–363
- `docs/BACKOFFICE_PLAN.md` Abgleich mit Produkt und Plattform, Z. 430–458
- `docs/BACKOFFICE_PLAN.md` Technik und Betrieb, Z. 380–429

## Abnahme

- [ ] Vertrag von Simon freigegeben
- [ ] Simulator beantwortet jeden Aufruf mit Beispieldaten ohne echte Personendaten
- [ ] Übergabe an den Orchestrator des Produkts für P-1 bis P-8
- [ ] Tests grün, keine echten Personendaten, keine Schlüssel im Repository
