"""Diagnostics Capteur Watch."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import CapteurWatchConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: CapteurWatchConfigEntry
) -> dict[str, Any]:
    """Réglages et résultat, sans les noms des appareils ni des pièces."""
    watcher = entry.runtime_data
    report = watcher.report
    return {
        "options": dict(entry.options),
        "last_check": watcher.last_check.isoformat() if watcher.last_check else None,
        "watched": report.watched if report else None,
        "findings": {
            kind: [
                {k: v for k, v in item.as_dict().items() if k not in ("name", "area")}
                for item in items
            ]
            for kind, items in report.findings.items()
        }
        if report
        else None,
    }
