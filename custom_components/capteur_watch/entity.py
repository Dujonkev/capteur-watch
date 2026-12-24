"""Base commune des entités Capteur Watch."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .watcher import CapteurWatcher


class CapteurWatchEntity(Entity):
    """Entité mise à jour après chaque vérification."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, watcher: CapteurWatcher, key: str) -> None:
        self.watcher = watcher
        self._attr_translation_key = key
        self._attr_unique_id = f"{watcher.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, watcher.entry.entry_id)},
            name="Capteur Watch",
            manufacturer="Capteur Watch",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """S'abonne aux vérifications."""
        self.async_on_remove(self.watcher.async_listen(self.async_write_ha_state))
