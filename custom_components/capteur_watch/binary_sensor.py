"""Alerte globale Capteur Watch."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CapteurWatchConfigEntry
from .entity import CapteurWatchEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CapteurWatchConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Ajoute l'alerte."""
    async_add_entities([AnyProblem(entry.runtime_data, "problem")])


class AnyProblem(CapteurWatchEntity, BinarySensorEntity):
    """Allumée dès qu'un capteur a un problème."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        """Inconnue avant la première vérification."""
        return self.watcher.report.total > 0 if self.watcher.report else None
