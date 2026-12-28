"""Sensoren für Spielstand, Statistik und Spielplan."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import DartsData, Live, Match, Player, Side, short
from .coordinator import DartsConfigEntry
from .entity import DartsEntity

PARALLEL_UPDATES = 0

STAGES = {
    "Last 128": "1. Runde",
    "Last 64": "2. Runde",
    "Last 32": "3. Runde",
    "Last 16": "Achtelfinale",
    "Quarter-Final": "Viertelfinale",
    "Semi-Final": "Halbfinale",
    "Final": "Finale",
}


@dataclass(frozen=True, kw_only=True)
class DartsSensorDescription(SensorEntityDescription):
    """Beschreibung mit Zugriff auf die Daten."""

    value: Callable[[DartsData], Any]
    attributes: Callable[[DartsData], dict[str, Any] | None] | None = None


def stage(match: Match | None) -> str | None:
    """Rundenname auf Deutsch."""
    return STAGES.get(match.stage, match.stage) if match else None


def player(data: DartsData, number: int) -> Player | None:
    """Spieler 1 oder 2 des laufenden Spiels."""
    if data.live is None:
        return None
    match = data.live_match
    if match and (found := match.player1 if number == 1 else match.player2):
        return found
    name = data.live.name1 if number == 1 else data.live.name2
    return Player(name, name.split(" ", 1)[-1]) if name else None


def live_value(getter: Callable[[Live], Any]) -> Callable[[DartsData], Any]:
    """Wert nur während eines Spiels, sonst unbekannt."""
    return lambda data: getter(data.live) if data.live else None


def side_value(
    number: int, getter: Callable[[Side], Any]
) -> Callable[[DartsData], Any]:
    """Wert einer Seite während eines Spiels."""
    return live_value(lambda live: getter(live.side1 if number == 1 else live.side2))


def score_attributes(data: DartsData) -> dict[str, Any] | None:
    """Kompletter Stand für Karten und Automationen."""
    if (live := data.live) is None:
        return None
    match = data.live_match
    one, two = player(data, 1), player(data, 2)
    return {
        "spieler_1": one.name if one else None,
        "spieler_2": two.name if two else None,
        "kurz_1": short(one),
        "kurz_2": short(two),
        "land_1": one.country if one else None,
        "land_2": two.country if two else None,
        "saetze_1": live.side1.sets,
        "saetze_2": live.side2.sets,
        "legs_1": live.side1.legs,
        "legs_2": live.side2.legs,
        "satz": live.current_set,
        "leg": live.current_leg,
        "saetze_zum_sieg": match.sets_total // 2 + 1 if match else None,
        "runde": stage(match),
    }


def throwing(data: DartsData) -> str | None:
    """Wer steht am Oche?"""
    if data.live is None or data.live.throwing is None:
        return None
    found = player(data, data.live.throwing)
    return found.name if found else None


def next_match(data: DartsData) -> Match | None:
    """Nächstes noch nicht begonnenes Spiel."""
    live_id = data.live.id if data.live else None
    return next(
        (
            match
            for match in data.tournament.matches
            if not match.finished and match.start and match.id != live_id
        ),
        None,
    )


def next_start(data: DartsData) -> datetime | None:
    """Beginn des nächsten Spiels."""
    match = next_match(data)
    return match.start if match else None


def next_attributes(data: DartsData) -> dict[str, Any] | None:
    """Paarung des nächsten Spiels."""
    if (match := next_match(data)) is None:
        return None
    return {
        "paarung": match.pairing,
        "spieler_1": match.player1.name if match.player1 else None,
        "spieler_2": match.player2.name if match.player2 else None,
        "runde": stage(match),
    }


def last_match(data: DartsData) -> Match | None:
    """Zuletzt beendetes Spiel."""
    finished = [match for match in data.tournament.matches if match.finished]
    return finished[-1] if finished else None


def last_attributes(data: DartsData) -> dict[str, Any] | None:
    """Details zum letzten Ergebnis."""
    if (match := last_match(data)) is None:
        return None
    winner = match.player1 if match.score1 > match.score2 else match.player2
    return {
        "sieger": winner.name if winner else None,
        "runde": stage(match),
        "beginn": match.start,
    }


def matches_today(data: DartsData) -> list[Match]:
    """Alle Spiele des heutigen Tages."""
    today = dt_util.now().date()
    return [
        match
        for match in data.tournament.matches
        if match.start and dt_util.as_local(match.start).date() == today
    ]


def today_attributes(data: DartsData) -> dict[str, Any]:
    """Heutige Spiele als Liste."""
    rows = []
    for match in matches_today(data):
        live = data.live if data.live and data.live.id == match.id else None
        if live:
            status, score = "läuft", f"{live.side1.sets}:{live.side2.sets}"
        elif match.finished:
            status, score = "beendet", f"{match.score1}:{match.score2}"
        else:
            status, score = "offen", None
        rows.append(
            {
                "uhrzeit": dt_util.as_local(match.start).strftime("%H:%M"),
                "paarung": match.pairing,
                "ergebnis": score,
                "status": status,
                "runde": stage(match),
            }
        )
    return {"spiele": rows}


def _side_sensors(number: int) -> list[DartsSensorDescription]:
    measurement = SensorStateClass.MEASUREMENT

    def name(data: DartsData) -> str | None:
        found = player(data, number)
        return found.name if found else None

    return [
        DartsSensorDescription(key=f"spieler_{number}", icon="mdi:account", value=name),
        DartsSensorDescription(
            key=f"saetze_{number}",
            icon="mdi:trophy-outline",
            state_class=measurement,
            value=side_value(number, lambda side: side.sets),
        ),
        DartsSensorDescription(
            key=f"legs_{number}",
            icon="mdi:counter",
            state_class=measurement,
            value=side_value(number, lambda side: side.legs),
        ),
        DartsSensorDescription(
            key=f"rest_{number}",
            icon="mdi:bullseye-arrow",
            value=side_value(number, lambda side: side.remaining),
        ),
        DartsSensorDescription(
            key=f"average_{number}",
            icon="mdi:chart-line",
            state_class=measurement,
            suggested_display_precision=2,
            value=side_value(number, lambda side: side.average),
        ),
        DartsSensorDescription(
            key=f"180er_{number}",
            icon="mdi:fire",
            state_class=measurement,
            value=side_value(number, lambda side: side.s180),
        ),
        DartsSensorDescription(
            key=f"checkout_{number}",
            icon="mdi:bullseye",
            native_unit_of_measurement=PERCENTAGE,
            state_class=measurement,
            suggested_display_precision=1,
            value=side_value(number, lambda side: side.checkout_pct),
        ),
    ]


SENSORS: list[DartsSensorDescription] = [
    DartsSensorDescription(
        key="spielstand",
        icon="mdi:scoreboard",
        value=live_value(lambda live: f"{live.side1.sets}:{live.side2.sets}"),
        attributes=score_attributes,
    ),
    *_side_sensors(1),
    *_side_sensors(2),
    DartsSensorDescription(key="am_wurf", icon="mdi:bullseye-arrow", value=throwing),
    DartsSensorDescription(
        key="letzte_aufnahme",
        icon="mdi:numeric",
        value=live_value(lambda live: live.last_score),
    ),
    DartsSensorDescription(
        key="runde",
        icon="mdi:tournament",
        value=lambda data: stage(data.live_match or next_match(data)),
    ),
    DartsSensorDescription(
        key="naechstes_spiel",
        icon="mdi:calendar-clock",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=next_start,
        attributes=next_attributes,
    ),
    DartsSensorDescription(
        key="letztes_ergebnis",
        icon="mdi:flag-checkered",
        value=lambda data: match.result if (match := last_match(data)) else None,
        attributes=last_attributes,
    ),
    DartsSensorDescription(
        key="spiele_heute",
        icon="mdi:calendar-today",
        value=lambda data: len(matches_today(data)),
        attributes=today_attributes,
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DartsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren anlegen."""
    async_add_entities(
        DartsSensor(entry.runtime_data, description) for description in SENSORS
    )


class DartsSensor(DartsEntity, SensorEntity):
    """Ein Wert der Darts-WM."""

    entity_description: DartsSensorDescription

    def __init__(self, coordinator, description: DartsSensorDescription) -> None:
        """Sensor anlegen."""
        super().__init__(coordinator, "sensor", description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Aktueller Wert."""
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Zusätzliche Angaben."""
        if self.entity_description.attributes is None:
            return None
        return self.entity_description.attributes(self.coordinator.data)
