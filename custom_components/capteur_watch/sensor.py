"""Compteurs Capteur Watch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CapteurWatchConfigEntry
from .entity import CapteurWatchEntity
from .watcher import LOW_BATTERY, SILENT, STATELESS, CapteurWatcher


async def async_setup_entry(
    hass: HomeAssistant, entry: CapteurWatchConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Ajoute les compteurs."""
    watcher = entry.runtime_data
    async_add_entities(
        [
            *(ProblemCount(watcher, kind) for kind in (SILENT, STATELESS, LOW_BATTERY)),
            WatchedCount(watcher),
        ]
    )


class ProblemCount(CapteurWatchEntity, SensorEntity):
    """Nombre d'appareils concernés par un problème, avec leur liste."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"devices"})

    def __init__(self, watcher: CapteurWatcher, kind: str) -> None:
        super().__init__(watcher, kind)
        self._kind = kind

    @property
    def native_value(self) -> int | None:
        """Inconnu avant la première vérification."""
        report = self.watcher.report
        return len(report.findings[self._kind]) if report else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Noms, puis détails."""
        report = self.watcher.report
        items = report.findings[self._kind] if report else []
        return {
            "names": [item.name for item in items],
            "devices": [item.as_dict() for item in items],
        }


class WatchedCount(CapteurWatchEntity, SensorEntity):
    """Nombre d'appareils surveillés."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _unrecorded_attributes = frozenset({"entities"})

    def __init__(self, watcher: CapteurWatcher) -> None:
        super().__init__(watcher, "watched")

    @property
    def native_value(self) -> int | None:
        """Total de la dernière vérification."""
        return self.watcher.report.watched if self.watcher.report else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Heure de la dernière vérification et entités suivies (non enregistrées)."""
        report = self.watcher.report
        return {
            "last_check": self.watcher.last_check,
            "entities": report.watched_entities if report else [],
        }
