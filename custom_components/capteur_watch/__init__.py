"""Capteur Watch : repère les capteurs qui ne parlent plus."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import PLATFORMS
from .watcher import CapteurWatcher, store_for

type CapteurWatchConfigEntry = ConfigEntry[CapteurWatcher]


async def async_setup_entry(hass: HomeAssistant, entry: CapteurWatchConfigEntry) -> bool:
    """Démarre la surveillance."""
    watcher = CapteurWatcher(hass, entry)
    entry.runtime_data = watcher
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await watcher.async_start()
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: CapteurWatchConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: CapteurWatchConfigEntry) -> bool:
    """Arrête la surveillance."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: CapteurWatchConfigEntry) -> None:
    """Efface l'historique."""
    await store_for(hass).async_remove()
