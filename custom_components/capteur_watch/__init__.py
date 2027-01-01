"""Capteur Watch : repère les capteurs qui ne parlent plus."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, PLATFORMS
from .watcher import CapteurWatcher, store_for

type CapteurWatchConfigEntry = ConfigEntry[CapteurWatcher]

CARD_URL = f"/{DOMAIN}_static/capteur-watch-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Enregistre la carte Lovelace intégrée Capteur Watch."""
    www_dir = Path(__file__).parent / "www"
    if getattr(hass, "http", None) is not None and www_dir.is_dir():
        await hass.http.async_register_static_paths(
            [StaticPathConfig(f"/{DOMAIN}_static", str(www_dir), cache_headers=False)]
        )
    if "frontend" in hass.config.components:
        add_extra_js_url(hass, CARD_URL)
    return True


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
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: CapteurWatchConfigEntry) -> None:
    """Efface l'historique."""
    await store_for(hass).async_remove()
