"""Auslesen von PDF und Foto mit Claude Haiku über einen Anbieter mit EU-Region.

Die KI liefert nur feste Felder (Schema unten). Sie bucht nie und löst nie eine Zahlung aus:
Dieses Modul schreibt ausschließlich Felder eines TC Beleg.
Das SDK wird erst beim Aufruf geladen; Tests ersetzen den Client durch eine Attrappe.
"""

import base64
import json

import frappe
from frappe import _

from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import (
	einstellungen,
	ki_region_in_eu,
)

FELDER = [
	"lieferant_name",
	"ust_id",
	"iban",
	"rechnungsnummer",
	"datum",
	"faellig",
	"waehrung",
	"netto",
	"steuer",
	"brutto",
	"positionen",
]

_TEXT_ODER_NULL = {"type": ["string", "null"]}
_ZAHL_ODER_NULL = {"type": ["number", "null"]}

SCHEMA = {
	"type": "object",
	"properties": {
		"lieferant_name": _TEXT_ODER_NULL,
		"ust_id": _TEXT_ODER_NULL,
		"iban": _TEXT_ODER_NULL,
		"rechnungsnummer": _TEXT_ODER_NULL,
		"datum": {"type": ["string", "null"], "description": "JJJJ-MM-TT"},
		"faellig": {"type": ["string", "null"], "description": "JJJJ-MM-TT"},
		"waehrung": {"type": ["string", "null"], "description": "ISO-Code, z. B. EUR"},
		"netto": _ZAHL_ODER_NULL,
		"steuer": _ZAHL_ODER_NULL,
		"brutto": _ZAHL_ODER_NULL,
		"positionen": {
			"type": "array",
			"items": {
				"type": "object",
				"properties": {
					"beschreibung": {"type": "string"},
					"menge": _ZAHL_ODER_NULL,
					"einzelpreis": _ZAHL_ODER_NULL,
					"betrag": {"type": "number", "description": "Netto der Position"},
					"steuersatz": _ZAHL_ODER_NULL,
				},
				"required": ["beschreibung", "menge", "einzelpreis", "betrag", "steuersatz"],
				"additionalProperties": False,
			},
		},
		"unsichere_felder": {"type": "array", "items": {"type": "string", "enum": FELDER}},
	},
	"required": [*FELDER, "unsichere_felder"],
	"additionalProperties": False,
}

ANWEISUNG = (
	"Du liest eine Eingangsrechnung oder einen Kassenbeleg eines deutschen Unternehmens aus. "
	"Übernimm nur, was auf dem Dokument steht, und erfinde nichts. Fehlt ein Wert oder ist er nicht "
	"sicher lesbar, setze null und nenne das Feld in unsichere_felder. Beträge als Zahl mit Punkt als "
	"Dezimalzeichen, Positionen mit Nettobetrag. Lieferant ist der Aussteller, nicht der Empfänger."
)

MEDIENTYPEN = {
	"pdf": ("document", "application/pdf"),
	"png": ("image", "image/png"),
	"jpg": ("image", "image/jpeg"),
	"jpeg": ("image", "image/jpeg"),
	"webp": ("image", "image/webp"),
	"gif": ("image", "image/gif"),
}


class KIFehler(Exception):
	pass


def modell(e) -> str:
	"""Modellname je Anbieter: Bedrock mit Vorsatz „anthropic.“, die anderen ohne."""
	name = (e.ki_modell or "").strip().removeprefix("anthropic.")
	return f"anthropic.{name}" if e.ki_anbieter == "Amazon Bedrock" else name


def _client(e):
	"""Client des Anbieters. Claude API nur zum Test (Entscheidung 5.12.2026); Bedrock und Vertex nur
	mit EU-Region."""
	geheim = e.get_password("ki_zugang_schluessel", raise_exception=False)
	if e.ki_anbieter == "Claude API":
		from tc_backoffice import geheimnis

		schluessel = geheim or geheimnis.lesen("anthropic_schluessel")
		if not schluessel:
			raise KIFehler(_("Für die Claude API fehlt der Schlüssel (TC_ANTHROPIC_SCHLUESSEL)."))
		from anthropic import Anthropic

		return Anthropic(api_key=schluessel)
	if not ki_region_in_eu(e.ki_region):
		raise KIFehler(_("Region {0} liegt nicht in der EU.").format(e.ki_region))
	if e.ki_anbieter == "Amazon Bedrock":
		from anthropic import AnthropicBedrockMantle

		return AnthropicBedrockMantle(
			aws_region=e.ki_region, aws_access_key=e.ki_zugang_id or None, aws_secret_key=geheim or None
		)
	if e.ki_anbieter == "Google Vertex AI":
		from anthropic import AnthropicVertex

		credentials = None
		if geheim:
			from google.oauth2 import service_account

			credentials = service_account.Credentials.from_service_account_info(
				json.loads(geheim), scopes=["https://www.googleapis.com/auth/cloud-platform"]
			)
		return AnthropicVertex(region=e.ki_region, project_id=e.ki_projekt, credentials=credentials)
	raise KIFehler(_("Unbekannter Anbieter {0}.").format(e.ki_anbieter))


def inhalt_fuer(dateiname: str, daten: bytes) -> dict:
	endung = (dateiname or "").rsplit(".", 1)[-1].lower()
	if endung not in MEDIENTYPEN:
		raise KIFehler(_("Dateityp {0} kann nicht ausgelesen werden (PDF oder Foto).").format(endung))
	art, typ = MEDIENTYPEN[endung]
	return {
		"type": art,
		"source": {"type": "base64", "media_type": typ, "data": base64.b64encode(daten).decode()},
	}


def auslesen(dateiname: str, daten: bytes) -> dict:
	"""Schickt das Dokument an Claude Haiku und gibt die festen Felder als Dict zurück."""
	e = einstellungen()
	if not e.ki_aktiv:
		raise KIFehler(_("Das KI-Auslesen ist in den TC Einstellungen ausgeschaltet."))
	antwort = _client(e).messages.create(
		model=modell(e),
		max_tokens=8000,
		system=ANWEISUNG,
		messages=[
			{
				"role": "user",
				"content": [
					inhalt_fuer(dateiname, daten),
					{"type": "text", "text": "Lies dieses Dokument aus."},
				],
			}
		],
		output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
	)
	if antwort.stop_reason != "end_turn":
		raise KIFehler(_("Die KI hat nicht vollständig geantwortet ({0}).").format(antwort.stop_reason))
	text = next((b.text for b in antwort.content if b.type == "text"), None)
	if not text:
		raise KIFehler(_("Die KI hat keine Daten geliefert."))
	try:
		daten = json.loads(text)
	except json.JSONDecodeError:
		raise KIFehler(_("Die Antwort der KI ist kein gültiges JSON."))
	fehlend = [f for f in SCHEMA["required"] if f not in daten]
	if fehlend:
		raise KIFehler(_("In der Antwort fehlen Felder: {0}").format(", ".join(fehlend)))
	return daten
