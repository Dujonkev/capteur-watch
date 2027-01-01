"""Cherche les capteurs muets, sans état ou à pile faible."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from math import ceil, isfinite
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_RESTORED,
    ATTR_UNIT_OF_MEASUREMENT,
    PERCENTAGE,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BATTERY,
    CONF_BATTERY_ONLY,
    CONF_EXCLUDED,
    CONF_EXCLUDED_LABELS,
    CONF_GRACE,
    CONF_SILENT,
    DATA_STARTED,
    DOMAIN,
    EVENT_PROBLEM,
    EVENT_RECOVERED,
    WATCHED_CLASSES,
)

SCAN_INTERVAL = timedelta(minutes=5)
NO_STATE = (STATE_UNKNOWN, STATE_UNAVAILABLE)

SILENT = "silent"
STATELESS = "stateless"
LOW_BATTERY = "low_battery"


def store_for(hass: HomeAssistant) -> Store[dict[str, str]]:
    """Fichier où la dernière nouvelle de chaque capteur est gardée."""
    return Store(hass, 1, DOMAIN)


@dataclass(slots=True)
class Finding:
    """Un appareil avec un problème."""

    device_id: str
    name: str
    area: str | None
    last_seen: datetime | None = None
    battery: float | None = None

    def as_dict(self) -> dict[str, Any]:
        """Version lisible pour les attributs et les événements."""
        data: dict[str, Any] = {"device_id": self.device_id, "name": self.name}
        if self.area:
            data["area"] = self.area
        if self.last_seen:
            data["last_seen"] = self.last_seen.isoformat()
        if self.battery is not None:
            data["battery"] = self.battery
        return data


@dataclass(slots=True)
class Report:
    """Résultat d'une vérification."""

    watched: int = 0
    watched_entities: list[str] = field(default_factory=list)
    findings: dict[str, list[Finding]] = field(
        default_factory=lambda: {SILENT: [], STATELESS: [], LOW_BATTERY: []}
    )

    @property
    def total(self) -> int:
        """Nombre d'appareils avec au moins un problème."""
        return len({item.device_id for items in self.findings.values() for item in items})


class CapteurWatcher:
    """Vérifie les capteurs toutes les cinq minutes."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.report: Report | None = None
        self.last_check: datetime | None = None
        self._silent = timedelta(hours=entry.options[CONF_SILENT])
        self._battery: float = entry.options[CONF_BATTERY]
        self._grace = timedelta(minutes=entry.options[CONF_GRACE])
        self._battery_only: bool = entry.options[CONF_BATTERY_ONLY]
        self._excluded = set(entry.options[CONF_EXCLUDED])
        # Absent des réglages enregistrés avant la 1.1.
        self._excluded_labels = set(entry.options.get(CONF_EXCLUDED_LABELS, []))
        self._store = store_for(hass)
        self._seen: dict[str, datetime] = {}
        self._dirty = False
        self._stopped = False
        self._trust_after: datetime | None = None
        self._listeners: list[Callable[[], None]] = []

    async def async_start(self) -> None:
        """Charge l'historique, puis attend la fin du démarrage."""
        for device_id, value in (await self._store.async_load() or {}).items():
            if when := dt_util.parse_datetime(value):
                self._seen[device_id] = when
        self.entry.async_on_unload(async_at_started(self.hass, self._on_started))

    async def async_stop(self) -> None:
        """Écrit l'historique en attente et annule la sauvegarde différée."""
        self._stopped = True
        if self._dirty:
            await self._store.async_save(self._dump())

    @callback
    def _on_started(self, hass: HomeAssistant) -> None:
        # Juste après un redémarrage, beaucoup de capteurs sont « inconnus » et les valeurs
        # restaurées ressemblent à des nouvelles fraîches : on laisse passer ce délai.
        # Changer un réglage recharge l'intégration sans redémarrer : le délai ne repart pas.
        now = dt_util.utcnow()
        self._trust_after = hass.data.setdefault(DATA_STARTED, now) + self._grace
        self.entry.async_on_unload(async_track_time_interval(hass, self._on_timer, SCAN_INTERVAL))
        if now >= self._trust_after:
            self.check()
        else:
            self.entry.async_on_unload(
                async_call_later(hass, self._trust_after - now, self._on_timer)
            )

    @property
    def minutes_left(self) -> int | None:
        """Minutes avant la première vérification ; None tant que Home Assistant démarre."""
        if self._trust_after is None:
            return None
        return max(0, ceil((self._trust_after - dt_util.utcnow()).total_seconds() / 60))

    @callback
    def _on_timer(self, now: datetime) -> None:
        self.check()

    @callback
    def async_listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Abonne une entité ; renvoie la fonction de désabonnement."""
        self._listeners.append(listener)

        @callback
        def _unsubscribe() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _unsubscribe

    @callback
    def check(self) -> None:
        """Passe tous les capteurs en revue."""
        now = dt_util.utcnow()
        if self._stopped or self._trust_after is None or now < self._trust_after:
            return
        report = Report()
        entities = er.async_get(self.hass)
        areas = _area_names(self.hass)
        present: set[str] = set()
        for device in _all_devices(dr.async_get(self.hass)):
            if (
                device.disabled
                or device.id in self._excluded
                or device.labels & self._excluded_labels
            ):
                continue
            entries = er.async_entries_for_device(entities, device.id)
            states = [
                (entry, state)
                for entry in entries
                if entry.platform != DOMAIN
                and (state := self.hass.states.get(entry.entity_id)) is not None
            ]
            finding = Finding(
                device.id,
                device.name_by_user or device.name or device.id,
                areas.get(device.area_id) if device.area_id else None,
            )
            batteries = [state for entry, state in states if _is_battery(entry, state)]
            level, low = self._battery_state(batteries)
            if low:
                finding.battery = level
                report.findings[LOW_BATTERY].append(finding)
            measures = [state for entry, state in states if _is_measure(entry, state)]
            if not measures or (self._battery_only and not batteries):
                continue
            report.watched += 1
            report.watched_entities.extend(state.entity_id for state in measures)
            present.add(device.id)
            finding.last_seen = self._last_seen(device.id, [state for _, state in states], now)
            if all(state.state in NO_STATE for state in measures):
                report.findings[STATELESS].append(finding)
            elif now - finding.last_seen >= self._silent:
                report.findings[SILENT].append(finding)
        report.watched_entities.sort()
        for items in report.findings.values():
            items.sort(key=lambda item: item.name.casefold())
        # Appareils supprimés ou exclus : leur historique ne sert plus.
        self._seen = {key: value for key, value in self._seen.items() if key in present}
        self._dirty = True
        self._store.async_delay_save(self._dump, 30)
        previous, self.report, self.last_check = self.report, report, now
        self._fire_events(previous, report)
        for listener in list(self._listeners):
            listener()

    def _last_seen(self, device_id: str, states: Iterable[State], now: datetime) -> datetime:
        """Dernière vraie nouvelle de l'appareil, toutes entités confondues."""
        assert self._trust_after is not None
        fresh = [
            state.last_reported
            for state in states
            if state.state not in NO_STATE and state.last_reported >= self._trust_after
        ]
        known = self._seen.get(device_id)
        if fresh:
            known = max(fresh) if known is None else max(known, *fresh)
        # Jamais entendu : on commence à compter maintenant plutôt que d'accuser à tort.
        self._seen[device_id] = known or now
        return self._seen[device_id]

    def _battery_state(self, batteries: list[State]) -> tuple[float | None, bool]:
        """Niveau le plus bas connu, et s'il faut changer la pile."""
        levels: list[float] = []
        flagged = False
        for state in batteries:
            if state.domain == "binary_sensor":
                flagged = flagged or state.state == STATE_ON
                continue
            if state.state.casefold() == "low":
                flagged = True
                continue
            try:
                value = float(state.state)
            except ValueError:
                continue
            if isfinite(value):
                levels.append(value)
        level = min(levels) if levels else None
        return level, flagged or (level is not None and level <= self._battery)

    def _dump(self) -> dict[str, str]:
        self._dirty = False
        return {device_id: when.isoformat() for device_id, when in self._seen.items()}

    @callback
    def _fire_events(self, previous: Report | None, current: Report) -> None:
        """Un événement par changement ; rien à la première vérification."""
        if previous is None:
            return
        for kind, items in current.findings.items():
            before = {item.device_id: item for item in previous.findings[kind]}
            after = {item.device_id: item for item in items}
            for device_id in after.keys() - before.keys():
                self.hass.bus.async_fire(
                    EVENT_PROBLEM, {"kind": kind, **after[device_id].as_dict()}
                )
            for device_id in before.keys() - after.keys():
                self.hass.bus.async_fire(
                    EVENT_RECOVERED, {"kind": kind, **before[device_id].as_dict()}
                )


def _all_devices(registry: dr.DeviceRegistry) -> list[dr.DeviceEntry]:
    """Tous les appareils : le registre donne les fiches, ou les identifiants sur les anciennes versions."""
    found = (
        item if isinstance(item, dr.DeviceEntry) else registry.async_get(item)
        for item in registry.devices
    )
    return [device for device in found if device is not None]


def _area_names(hass: HomeAssistant) -> dict[str, str]:
    return {area.id: area.name for area in ar.async_get(hass).async_list_areas()}


def _device_class(entry: er.RegistryEntry, state: State) -> str | None:
    return (
        state.attributes.get(ATTR_DEVICE_CLASS) or entry.device_class or entry.original_device_class
    )


def _is_measure(entry: er.RegistryEntry, state: State) -> bool:
    # Les entités de diagnostic (température d'une puce…) ne font pas d'un appareil un capteur.
    return (
        entry.entity_category is None
        and not state.attributes.get(ATTR_RESTORED)
        and _device_class(entry, state) in WATCHED_CLASSES.get(entry.domain, ())
    )


def _is_battery(entry: er.RegistryEntry, state: State) -> bool:
    if entry.domain not in WATCHED_CLASSES:
        return False
    if _device_class(entry, state) == "battery":
        return entry.domain == "binary_sensor" or (
            state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, PERCENTAGE) == PERCENTAGE
        )
    # Certains capteurs Tuya donnent « low », « medium » ou « high » au lieu d'un pourcentage.
    return entry.domain == "sensor" and "battery_state" in entry.unique_id
