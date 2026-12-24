"""Configuration de Capteur Watch depuis l'interface."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector
import voluptuous as vol

from .const import (
    CONF_BATTERY,
    CONF_BATTERY_ONLY,
    CONF_EXCLUDED,
    CONF_EXCLUDED_LABELS,
    CONF_GRACE,
    CONF_SILENT,
    DEFAULTS,
    DOMAIN,
)


def _number(low: float, high: float, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=low,
            max=high,
            step=1,
            unit_of_measurement=unit,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SILENT): _number(1, 336, "h"),
        vol.Required(CONF_BATTERY): _number(1, 90, "%"),
        vol.Required(CONF_GRACE): _number(1, 120, "min"),
        vol.Required(CONF_BATTERY_ONLY): selector.BooleanSelector(),
        vol.Optional(CONF_EXCLUDED, default=[]): selector.DeviceSelector(
            selector.DeviceSelectorConfig(multiple=True)
        ),
        vol.Optional(CONF_EXCLUDED_LABELS, default=[]): selector.LabelSelector(
            selector.LabelSelectorConfig(multiple=True)
        ),
    }
)


class CapteurWatchConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ajout de la surveillance (une seule par installation)."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Réglages, préremplis."""
        if user_input is not None:
            return self.async_create_entry(title="Capteur Watch", data={}, options=user_input)
        return self.async_show_form(
            step_id="user", data_schema=self.add_suggested_values_to_schema(SCHEMA, DEFAULTS)
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> CapteurWatchOptionsFlow:
        """Réglages modifiables après l'ajout."""
        return CapteurWatchOptionsFlow()


class CapteurWatchOptionsFlow(OptionsFlow):
    """Modification des réglages."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Les mêmes réglages qu'à l'ajout."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, self.config_entry.options),
        )
