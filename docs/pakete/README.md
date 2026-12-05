# Arbeitspakete Backoffice

Plan: `docs/BACKOFFICE_PLAN.md` (Stand 4.12.2026). Ein Paket ist eine Datei, ein Zweig, ein PR.

| Paket | Titel | Stufe | Bis | Hängt ab von |
| --- | --- | --- | --- | --- |
| [BO-00](BO-00.md) | Repository und Docker-Umgebung | 0 | 9.12.2026 | – |
| [BO-01](BO-01.md) | Apps prüfen und festschreiben | 0 | 9.12.2026 | BO-00 |
| [BO-02](BO-02.md) | Gerüst der eigenen App | 0 | 9.12.2026 | BO-01 |
| [SV-1](SV-1.md) | Schnittstellenvertrag Produkt | 0 | 9.12.2026 | BO-00 |
| [BO-03](BO-03.md) | Firma, Konten, Artikel, Preise | 1 | 11.12.2026 | BO-02 |
| [BO-04](BO-04.md) | Rollen, Rechte, Oberfläche | 1 | 11.12.2026 | BO-03 |
| [BO-05](BO-05.md) | Vertrieb, Onboarding, Support | 1 | 11.12.2026 | BO-04 |
| [BO-06](BO-06.md) | Druckvorlagen und E-Rechnung | 1 | 11.12.2026 | BO-03 |
| [BO-07](BO-07.md) | Abo-Modul fest einstellen | 2 | 18.12.2026 | BO-03, BO-04 |
| [BO-08](BO-08.md) | Schnittstelle: Grundlage und Mandant anlegen | 2 | 18.12.2026 | SV-1, BO-05 |
| [BO-09](BO-09.md) | Abgleich und Mandantenstatus | 2 | 18.12.2026 | BO-08 |
| [BO-10](BO-10.md) | Paketwechsel, Laufzeitende, Nur lesen | 2 | 18.12.2026 | BO-07, BO-09 |
| [BO-11](BO-11.md) | Nutzungsmeldung und Verbrauchszeilen | 2 | 18.12.2026 | BO-07, BO-09 |
| [BO-12](BO-12.md) | Prüfung, Buchung, Versand | 2 | 18.12.2026 | BO-11, BO-06 |
| [BO-13](BO-13.md) | Durchstich | 2 | 18.12.2026 | BO-10, BO-12 |
| [BO-14](BO-14.md) | Vertrag und Unterschrift | 2 | 18.12.2026 | BO-05 |
| [BO-15](BO-15.md) | Mahnung und Nur-Lese-Vorschlag | 3 | 23.12.2026 | BO-10, BO-12 |
| [BO-16](BO-16.md) | Lastschrift über Revolut | 3 | 23.12.2026 | BO-12 |
| [BO-17](BO-17.md) | Bank und Belege | 3 | 23.12.2026 | BO-03 |
| [BO-18](BO-18.md) | Termine und Telefonie | 3 | 23.12.2026 | BO-05 |
| [BO-19](BO-19.md) | Ein- und Austritt | 3 | 23.12.2026 | BO-04 |
| [BO-20](BO-20.md) | Was ist neu und Aktualisierung | 3 | 23.12.2026 | BO-08 |
| [BO-21](BO-21.md) | Image und nächtliche Aktualisierung | 4 | 31.12.2026 | BO-02 |
| [BO-22](BO-22.md) | Server, Sicherung, Überwachung | 4 | 31.12.2026 | BO-21 |
| [BO-23](BO-23.md) | Bestandsträger und Monatsprobelauf | 4 | 31.12.2026 | BO-13, BO-22 |
| [BO-25](BO-25.md) | Pakete und KI-Steuerung im Desk (Entwurf) | 3 | 23.12.2026 | BO-09, SV-1 |
| [BO-24](BO-24.md) | Rechnungen ans Produkt | später | 1. Quartal 2027 | BO-12 |
