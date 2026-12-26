"""Bouton « Vérifier maintenant »."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CapteurWatchConfigEntry
from .const import DOMAIN
from .entity import CapteurWatchEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CapteurWatchConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Ajoute le bouton."""
    async_add_entities([CheckNow(entry.runtime_data, "check_now")])


class CheckNow(CapteurWatchEntity, ButtonEntity):
    """Lance une vérification sans attendre."""

    async def async_press(self) -> None:
        """Explique l'attente pendant le délai qui suit un redémarrage."""
        minutes = self.watcher.minutes_left
        if minutes is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="starting")
        if minutes:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="waiting",
                translation_placeholders={"minutes": str(minutes)},
            )
        self.watcher.check()
