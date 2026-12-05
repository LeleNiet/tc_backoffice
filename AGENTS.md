# Backoffice Träger Complete: Hinweise für Coding-Agenten

Gilt für jede Sitzung. Lesen, was die Aufgabe braucht: die Auftragsdatei `docs/pakete/<Paket>.md` und die dort genannten Abschnitte des Plans.

## Arbeitsweise

- Ein Paket ist eine Auftragsdatei, ein Zweig `claude/c-<paket-klein>`, ein PR gegen `main`. Nie auf `main` arbeiten oder pushen.
- Bauen und testen nur in der Container-Umgebung (`make site`, ab BO-02 `make test`). Auf Servern wird nichts von Hand eingerichtet.
- Tempo-Regel (Vorgabe 5.12.2026, gilt für alle Pakete und Threads, bis sie aufgehoben wird): keine Prüf-Agenten. Der Thread testet selbst (`make test`, Skript-Tests) und führt seinen PR danach selbst per Squash nach `main` zusammen; Paketzweige werden nach dem Zusammenführen gelöscht. Es laufen nur Opus 5.5, Sonnet 5.5 und Haiku 5.5.
- Dateien einzeln stagen, nie `git add .` oder `git add -A`.

## Leitplanken

- Jede App muss sich jederzeit auf einen neuen Stand ihres Zweigs heben lassen (Vorgabe 5.12.2026). Deshalb kein Eingriff in den Code von Frappe, ERPNext, CRM, Helpdesk, HR oder anderen fremden Apps, keine kopierten und geänderten fremden Dateien, keine Überschreibung fremder Python-Klassen (`override_doctype_class`) und keine Abhängigkeit von internen Funktionen, wo es einen Hook oder eine öffentliche Schnittstelle gibt. Erweitert wird nur über `tc_backoffice`: Custom Fields, eigene DocTypes, Hooks, Client Scripts, Druckvorlagen, Fixtures, Einrichtungsskripte.
- Jede Einrichtung liegt als Datei in der App und läuft wiederholbar; nichts wird nur im Desk geklickt.
- Nur Apps mit Zweig `version-16`, Raven und Insights auf festem geprüftem Stand; jede App mit genauem Commit in `deploy/apps.json`.
- Oberfläche nur im Design von ERPNext (Vorgabe 5.12.2026): DocTypes mit Formular- und Listenansicht, Workspaces, Berichte, Knöpfe und Dialoge von Frappe. Keine eigene Oberfläche, kein eigenes CSS, keine eigene Seite mit eigenem Aufbau.
- Offene Geschäftsregeln als änderbare Einstellung mit Vorschlag bauen und im PR nennen, nichts erfinden.

## Untergrenze

- Geld und Unterrichtseinheiten: jede Änderung mit Test, Cent-genau.
- Rechte: gesperrt ist alles, was nicht ausdrücklich erlaubt ist; jede neue Rolle oder Freigabe mit Test.
- Keine echten Personendaten in Tests, Fixtures, Commits und Protokollen.
- Schlüssel und Passwörter nie im Repository; externe Dienste nur über Schalter in den Einstellungen und gegen Attrappen getestet.
- Eingehende Meldungen (Documenso, Revolut) nie allein vertrauen: Signatur oder Geheimnis prüfen, Status beim Anbieter nachlesen, nur einmal verarbeiten.
- Nichts an echte Menschen versenden ohne Freigabe.
