"""Gemeinsame Basis der Entitäten."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DartsCoordinator


class DartsEntity(CoordinatorEntity[DartsCoordinator]):
    """Entität am Gerät 'Darts-WM'."""

    _attr_has_entity_name = True
    _attr_attribution = "Daten: PDC Match Centre (pdc.tv)"

    def __init__(self, coordinator: DartsCoordinator, domain: str, key: str) -> None:
        """Entität anlegen."""
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{DOMAIN}_{key}"
        # Feste IDs, unabhängig von der Sprache des Systems.
        self.entity_id = f"{domain}.{DOMAIN}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, DOMAIN)},
            name="Darts-WM",
            manufacturer="PDC",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://www.pdc.tv/",
        )
