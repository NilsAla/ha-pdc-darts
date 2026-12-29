# Darts-WM für Home Assistant

Live-Spielstand der PDC-Darts-Weltmeisterschaft als Sensoren. Kein Konto, kein Schlüssel nötig.

## Installation

1. HACS bzw. Marketplace → Benutzerdefinierte Repositories → `https://github.com/NilsAla/ha-pdc-darts`, Typ **Integration**
2. Herunterladen und Home Assistant neu starten
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Darts-WM Live**

## Entitäten

| Entität | Inhalt |
| --- | --- |
| `binary_sensor.darts_wm_live` | an, solange ein Spiel läuft |
| `sensor.darts_wm_spielstand` | Stand als Text, alle Einzelwerte als Attribute |
| `sensor.darts_wm_spieler_1` / `_2` | Namen |
| `sensor.darts_wm_saetze_1` / `_2`, `legs_1` / `_2` | Sätze, Legs im laufenden Satz |
| `sensor.darts_wm_rest_1` / `_2` | Restpunkte im laufenden Leg |
| `sensor.darts_wm_average_1` / `_2`, `180er_1` / `_2`, `checkout_1` / `_2` | Statistik |
| `sensor.darts_wm_am_wurf`, `letzte_aufnahme` | wer wirft, letzte Aufnahme |
| `sensor.darts_wm_runde` | Runde |
| `sensor.darts_wm_naechstes_spiel` | Beginn, Paarung als Attribut |
| `sensor.darts_wm_letztes_ergebnis`, `spiele_heute` | Ergebnis, Tagesprogramm |
| `number.darts_wm_verzoegerung` | Schieberegler 0–180 s für Anzeigen, die nicht vor dem TV-Stream sein sollen. Die Sensoren selbst bleiben live, die Automation wartet. |

Die Live-Werte sind `unbekannt`, wenn gerade kein Spiel läuft.

## Abfrage

Alle 3 s während eines Spiels, alle 30 s rund um den geplanten Beginn, sonst alle 15 min.

## Datenquelle

Die Daten stammen aus den öffentlich abrufbaren Quellen des Match-Centres auf pdc.tv. Das ist keine
offizielle Schnittstelle: Die PDC kann sie jederzeit ändern oder abschalten. Das Projekt steht in keiner
Verbindung zur PDC.

## Tests

`pytest-homeassistant-custom-component` installieren, dann `pytest`.
