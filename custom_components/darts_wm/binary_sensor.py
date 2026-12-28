"""Binärsensor: läuft gerade ein Spiel?"""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DartsConfigEntry
from .entity import DartsEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DartsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Binärsensor anlegen."""
    async_add_entities([DartsLiveSensor(entry.runtime_data, "binary_sensor", "live")])


class DartsLiveSensor(DartsEntity, BinarySensorEntity):
    """An, solange ein WM-Spiel läuft."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    @property
    def is_on(self) -> bool:
        """Läuft ein Spiel?"""
        return self.coordinator.data.live is not None
