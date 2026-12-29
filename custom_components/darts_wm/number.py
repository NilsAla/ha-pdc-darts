"""Schieberegler: Verzögerung der Anzeige gegenüber den Live-Daten."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberMode,
    RestoreNumber,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEFAULT_DELAY, MAX_DISPLAY_DELAY
from .coordinator import DartsConfigEntry
from .entity import DartsEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DartsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Regler anlegen."""
    async_add_entities([DartsDelayNumber(entry.runtime_data, "number", "verzoegerung")])


class DartsDelayNumber(DartsEntity, RestoreNumber):
    """Sekunden, um die eine Anzeige dem TV-Stream angepasst wird.

    Die Sensoren bleiben live; Automationen lesen den Wert und warten entsprechend.
    """

    _attr_device_class = NumberDeviceClass.DURATION
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.SLIDER
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_native_min_value = 0
    _attr_native_max_value = MAX_DISPLAY_DELAY
    _attr_native_step = 1
    _attr_native_value = DEFAULT_DELAY

    @property
    def available(self) -> bool:
        """Auch bei gestörter Datenquelle einstellbar."""
        return True

    async def async_added_to_hass(self) -> None:
        """Letzten Wert nach einem Neustart übernehmen."""
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last and last.native_value is not None:
            self._attr_native_value = last.native_value

    async def async_set_native_value(self, value: float) -> None:
        """Neuen Wert setzen."""
        self._attr_native_value = value
        self.async_write_ha_state()
