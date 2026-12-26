"""Constantes de Capteur Watch."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "capteur_watch"
PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR]

CONF_SILENT = "silent_hours"
CONF_BATTERY = "battery_level"
CONF_GRACE = "grace_minutes"
CONF_BATTERY_ONLY = "battery_only"
CONF_EXCLUDED = "excluded_devices"
CONF_EXCLUDED_LABELS = "excluded_labels"

DEFAULTS = {
    CONF_SILENT: 24,
    CONF_BATTERY: 20,
    CONF_GRACE: 15,
    CONF_BATTERY_ONLY: True,
    CONF_EXCLUDED: [],
    CONF_EXCLUDED_LABELS: [],
}

# Un appareil est surveillé s'il a au moins une mesure de ce type.
WATCHED_CLASSES = {
    "sensor": {
        "carbon_dioxide",
        "humidity",
        "illuminance",
        "moisture",
        "pressure",
        "temperature",
    },
    "binary_sensor": {
        "carbon_monoxide",
        "door",
        "garage_door",
        "gas",
        "moisture",
        "motion",
        "occupancy",
        "opening",
        "presence",
        "smoke",
        "tamper",
        "vibration",
        "window",
    },
}

# Heure du démarrage, gardée quand les réglages changent.
DATA_STARTED = f"{DOMAIN}_started"

EVENT_PROBLEM = f"{DOMAIN}_problem"
EVENT_RECOVERED = f"{DOMAIN}_recovered"
