# Prüfung der Apps (BO-01)

Stand 5.12.2026. Alle Apps stehen mit genauem Commit in [`deploy/apps.json`](../deploy/apps.json). Das Image baut [`deploy/Containerfile`](../deploy/Containerfile) auf `frappe/erpnext:v16.62.0` auf (Basis- und Bau-Image per Digest fest); Frappe und ERPNext kommen aus diesem Basis-Image, der Bau bricht ab, wenn `apps.json` einen anderen Stand nennt.

## Stände

| App | Quelle | Zweig | Commit | Lizenz | Bemerkung |
| --- | --- | --- | --- | --- | --- |
| frappe | frappe/frappe | version-16 | `042b5897` | MIT | aus dem Basis-Image (16.63.1) |
| erpnext | frappe/erpnext | version-16 | `76df2a3f` | GPL-3.0 | aus dem Basis-Image (16.62.0) |
| payments | frappe/payments | version-16 | `b51f7a98` | MIT | |
| erpnext_germany | alyf-de/erpnext_germany | version-16 | `4233b6f5` | GPL-3.0 | |
| eu_einvoice | alyf-de/eu_einvoice | version-16 | `a001d94f` | GPL-3.0 | |
| erpnext_datev | alyf-de/erpnext_datev | version-16 | `55de91b9` | GPL-3.0 | |
| pdf_on_submit | alyf-de/pdf_on_submit | version-16 | `8dbbf9e2` | GPL-3.0 | |
| crm | frappe/crm | version-16 | `8daa5cab` | AGPL-3.0 | |
| telephony | frappe/telephony | develop | `99c0c3b2` | AGPL-3.0 | von Helpdesk vorausgesetzt, hat keinen Zweig `version-16`; fest |
| helpdesk | frappe/helpdesk | version-16 | `937f42f4` | AGPL-3.0 | |
| hrms | frappe/hrms | version-16 | `81ab63c7` | GPL-3.0 | |
| working_time | alyf-de/working_time | version-16 | `395a096e` | GPL-3.0 | |
| lms | frappe/lms | version-16 | `5c91ba5a` | AGPL-3.0 | App-Name im Code `lms` |
| insights | frappe/insights | main | `bc2f2bab` | GPL-3.0 | kein Zweig `version-16`; fest |
| sipgate | alyf-de/frappe_sipgate | version-16 | `22c05144` | GPL-3.0 | |
| passkeys | andrometiq/frappe-passkeys | version-16 | `c4cbd5bc` | MIT | Prüfung unten |
| raven | The-Commit-Company/raven | main | `1771d07e` | AGPL-3.0 | kein Zweig `version-16`; fest |

Die fünfzehn Apps des Plans sind alle außer Frappe selbst und Telephony; Telephony kommt als Voraussetzung von Helpdesk hinzu. Alle Apps laufen unverändert und nur intern. Die AGPL verlangt Veröffentlichung nur bei geänderten Apps; fremde Apps ändern wir nach AGENTS.md nie (rechtlich nicht geprüft).

Stände heben: `python3 scripts/pin_apps.py` hebt alle Apps ohne `fest` auf den neuesten Commit ihres Zweigs, `--check` prüft nur. Frappe und ERPNext folgen dem Basis-Image (`BASIS_IMAGE` im Containerfile und `app-revisions.json` des Images), Raven, Insights und Telephony werden nur nach eigener Prüfung von Hand gehoben.

## Ergebnis der gemeinsamen Installation

Geprüft am 5.12.2026 mit `make reset` und `make site` auf dem Image `tc-backoffice:dev`: Alle 17 Apps und `tc_backoffice` installieren in der Reihenfolge von `apps.json` ohne Fehler, `bench migrate` läuft durch, `bench list-apps` zeigt alle. Der Bau prüft den Commit jeder App zweimal: beim Holen und nach der Installation, bevor die Git-Ordner entfernt werden; Frappe und ERPNext gegen das Basis-Image. Erst dann schreibt er `app-revisions.json`. Ein zweiter Bau liefert deshalb denselben Quellcode der Apps. Nicht fest sind bisher die Python- und Node-Abhängigkeiten der Apps (sie folgen den Angaben und `yarn.lock` der Apps); eine Sperrdatei mit Prüfsummen kommt mit BO-21. Bis dahin prüft der Bau die eine sicherheitskritische Abhängigkeit, `pyasn1 >= 0.6.4`, ausdrücklich.

Zwei harmlose Meldungen beim Migrieren:

- `nltk_data`: Die Suche lädt beim ersten Lauf Sprachdaten aus dem Netz. Hinter einem TLS-Proxy scheitert das, die Suche arbeitet dann ohne diese Zusatzdaten. Auf dem Server mit freiem Netz tritt die Meldung nicht auf; sonst lädt BO-21 die Daten ins Image.
- „flow server not running“ (Helpdesk): Der Flow-Server ist eine Zusatzfunktion von Helpdesk, die wir nicht nutzen.

## Offene Prüfpunkte des Plans

**European e-Invoice hängt die XML an.** Beim Buchen einer Ausgangsrechnung hängt die App die XRechnung-XML selbst an (`attach_xml_on_submit`), aber nur wenn in den „E Invoice Settings“ der Schalter „Auto Attach XML“ gesetzt ist (Vorgabe aus) und die Rechnung das Profil `XRECHNUNG` hat. Für ZUGFeRD wird die XML beim PDF-Abruf in das PDF eingebettet. Folge für BO-07: Einstellung per Einrichtungsskript setzen und Profil je Kunde festlegen.

**Helpdesk füllt sein Kundenfeld selbst.** Das Feld `customer` am Ticket verweist auf „HD Customer“, nicht auf den ERPNext-Kunden. Helpdesk setzt es bei neuen Tickets selbst, wenn in den „HD Settings“ „auto_set_customer_from_contact“ an ist und der Kontakt genau einem HD-Kunden zugeordnet ist. Folge für das Helpdesk-Paket: zu jedem Kunden einen gleichnamigen HD-Kunden anlegen, Kontakte beiden zuordnen, Schalter per Einrichtung setzen.

**ERPNext Germany und DATEV unter v16.** Beide haben einen Zweig `version-16` und installieren ohne Fehler (siehe oben). Die Debitorennummer liegt bei ERPNext DATEV im Feld `debtor_creditor_number` der Kundenkonten („Party Account“) je Firma; BO-03 vergibt sie dort.

## Passkeys

Code-Prüfung von `andrometiq/frappe-passkeys`, Commit `c4cbd5bc`, durch einen unabhängigen Prüf-Agenten (Sonnet 5.5). Die App ersetzt keine Frappe-Dateien, sondern meldet sich über Hooks als zweiter Faktor an; die WebAuthn-Prüfung übernimmt die Bibliothek `webauthn`.

**Empfehlung: einsetzen, mit Auflagen.** Die eingebaute Zwei-Faktor-Anmeldung von Frappe bleibt eingeschaltet. Für Personen mit Passkey ist der Rückweg bei Verlust der zweite Schlüssel oder die Wiederherstellung durch den Administrator, denn Auflage 1 schaltet den Prüfcode als Ersatz ab.

1. Passkey nur als zweiter Faktor: `passkey_2fa_allow_otp_fallback = 0`, Anmeldung ohne Passwort aus.
2. Frappe-2FA dauerhaft an, je Person zwei Schlüssel; die Wiederherstellung durch den Administrator wird vor dem Start einmal geübt und das Ergebnis festgehalten.
3. Commit fest wie oben, `pyasn1 >= 0.6.4` (der Bau bricht sonst ab); Anheben nur per PR mit Durchsicht der Änderungen und Sicherheitsprüfung, frühestens sieben Tage nach Erscheinen; einen Spiegel des Repositorys in der eigenen Organisation erwägen; vor jedem Frappe-Update Anmeldetest; prüfen, dass Frappe keine eigene `frappe/passkey.py` mitbringt, die kollidiert.
4. `developer_mode` und `allow_tests` in der Produktion verboten (Prüfung in BO-22).
5. `passkey_sign_count_hard_fail = 1`, `passkey_allow_first_enrollment_on_external_login = 0`, Benachrichtigung bei Änderung an.
6. Der vorgeschaltete Proxy muss `X-Forwarded-For` überschreiben, nicht anhängen.
7. Nach jeder Änderung von Domain oder `host_name` die Passkey-Einstellungen prüfen (Relying Party).

Die Einstellungen 1, 5 und 7 setzt das Anmeldepaket per Einrichtungsskript.

## Bau des Images

```bash
make image                                   # baut tc-backoffice:dev
make image CA_BUNDLE=/pfad/zur/ca-kette.pem  # hinter einem TLS-Proxy
```

`CA_BUNDLE` reicht auch die Proxy-Variablen an den Bau weiter und nutzt das Netz des Rechners; das ist nur für Entwicklungsrechner hinter einem Proxy gedacht, nie für Server oder CI.

Stufe 1 holt jede App genau auf ihrem Commit (der Bau bricht ab, wenn der Commit nicht passt) und baut Wheels für Pakete mit C-Erweiterungen. Stufe 2 installiert die Apps in das Basis-Image und baut ihre Oberflächen. Git-Verzeichnisse werden entfernt; `app-revisions.json` im Image nennt die Stände aus `apps.json`.
