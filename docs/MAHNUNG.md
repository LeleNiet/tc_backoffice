# Mahnung und Vorschlag „nur lesen“ (BO-15)

Grundlage: `docs/BACKOFFICE_PLAN.md`, Abschnitte „Zahlung und Mahnung“ und „5. Mahnung und Nur-Lese-Zugang“.

## Ablauf

1. Die Rechnung ist nach dem Zahlungsziel fällig (Vorgabe 14 Tage).
2. Der tägliche Mahnlauf (`tc_backoffice.mahnung.mahnlauf`) legt je überfälliger Rechnung die nächste Stufe im Mahnwesen von ERPNext an (DocType „Mahnung“/Dunning):
   - Zahlungserinnerung am Tag nach der Fälligkeit (Einstellung „Zahlungserinnerung“, Vorschlag 1 Tag),
   - 1. und 2. Mahnung im Abstand von je 14 Tagen nach der vorigen gebuchten Stufe.
   Liegt zu einer Rechnung ein Entwurf, wartet der Lauf, bis er gebucht oder verworfen ist.
3. Ohne den Schalter „Mahnungen selbst buchen und per E-Mail senden“ bleiben die Mahnungen Entwürfe. Die Buchhaltung prüft, bucht und sendet sie mit den Knöpfen von ERPNext. Mit Schalter bucht der Lauf sie und sendet sie als PDF an die E-Mail-Adresse der Rechnung oder des Kunden. Scheitert das Senden, bleibt die Mahnung gebucht und trägt einen Kommentar.
4. Ist die 2. Mahnung nach ihrer Frist (Vorschlag 14 Tage) noch offen, legt der Lauf einen „Vorschlag nur lesen“ an und meldet ihn in Raven. Je Kunde gibt es höchstens einen offenen Vorschlag.
5. Support, Buchhaltung oder Geschäftsführung rufen an, kündigen die Einschränkung an und vermerken den Anruf am Vorschlag.
6. Ein Gründer (Rolle TC Geschäftsführung), der den Kunden nicht betreut (Feld „Kundenbetreuer“ am Kunden), gibt frei oder lehnt mit Begründung ab. Die Freigabe setzt im Produkt „nur lesen“ mit Grund Zahlungsverzug (`wechsel.einschraenkung_setzen`).
7. Nach Zahlungseingang erledigt ERPNext die Mahnungen. Ist nichts mehr überfällig, hebt `wechsel.zahlung_gebucht` die Einschränkung auf, aber nur beim Grund Zahlungsverzug, und offene Vorschläge werden erledigt.

Wird eine Zahlung zurückgegeben (Rücklastschrift, Stornierung der Zahlung), öffnet ERPNext die Mahnungen der Rechnung wieder. Der Lauf setzt mit der nächsten Stufe fort und beginnt nicht von vorn.

## Einstellungen (TC Einstellungen, Reiter „Mahnung“)

| Feld | Vorgabe | Herkunft |
| --- | --- | --- |
| Mahnlauf aktiv | an | |
| Zahlungserinnerung (Tage nach Fälligkeit) | 1 | Vorschlag, Bestätigung offen |
| Abstand der Mahnstufen | 14 | Plan |
| Vorschlag „nur lesen“ (Tage nach der 2. Mahnung) | 14 | Vorschlag, Bestätigung offen |
| Mahnungen selbst buchen und senden | aus | Vorschlag: erst nach Freigabe des Versands |
| Freigabe nur nach vermerktem Anruf | an | Plan |

Gebühr, Zinsen und Texte stehen an den drei Mahnarten „TC Zahlungserinnerung“, „TC 1. Mahnung“, „TC 2. Mahnung“. Vorschlag: keine Gebühr, keine Zinsen. Die Einrichtung legt sie nur an, wenn sie fehlen, und überschreibt Änderungen im Desk nicht.
