# DISCLAIMER: NOT A SAFETY DEVICE. FOR EDUCATIONAL PURPOSES ONLY. USE AT YOUR OWN RISK.
# Do not rely on this code to protect life or property. It is not a substitute for
# certified, interlinked smoke/CO alarms. Provided "as is" without warranty of any kind.
"""Config flow: create a group of linked Heiman alarms from the UI."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_AUTO_SILENCE,
    CONF_DURATION,
    CONF_SIRENS,
    CONF_SKIP_SOURCE,
    CONF_TEST_DURATION,
    CONF_TRIGGERS,
    CONF_Z2M_BASE_TOPIC,
    CONF_Z2M_DEVICES,
    CONF_Z2M_MODE,
    DEFAULT_AUTO_SILENCE,
    DEFAULT_DURATION,
    DEFAULT_SKIP_SOURCE,
    DEFAULT_TEST_DURATION,
    DEFAULT_Z2M_BASE_TOPIC,
    DEFAULT_Z2M_MODE,
    DOMAIN,
    TRIGGER_DEVICE_CLASSES,
    Z2M_MODES,
)


def _schema(defaults: dict[str, Any], include_name: bool) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if include_name:
        fields[vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, "Smoke alarms"))] = (
            selector.TextSelector()
        )
    fields.update(
        {
            vol.Required(CONF_TRIGGERS, default=defaults.get(CONF_TRIGGERS, [])): selector.EntitySelector(
                selector.EntitySelectorConfig(
                    domain="binary_sensor",
                    device_class=TRIGGER_DEVICE_CLASSES,
                    multiple=True,
                )
            ),
            vol.Optional(CONF_SIRENS, default=defaults.get(CONF_SIRENS, [])): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["siren", "switch", "script"], multiple=True)
            ),
            vol.Optional(CONF_Z2M_DEVICES, default=defaults.get(CONF_Z2M_DEVICES, [])): selector.TextSelector(
                selector.TextSelectorConfig(multiple=True)
            ),
            vol.Optional(
                CONF_Z2M_BASE_TOPIC, default=defaults.get(CONF_Z2M_BASE_TOPIC, DEFAULT_Z2M_BASE_TOPIC)
            ): selector.TextSelector(),
            vol.Optional(CONF_Z2M_MODE, default=defaults.get(CONF_Z2M_MODE, DEFAULT_Z2M_MODE)): selector.SelectSelector(
                selector.SelectSelectorConfig(options=Z2M_MODES, translation_key="z2m_mode")
            ),
            vol.Optional(CONF_DURATION, default=defaults.get(CONF_DURATION, DEFAULT_DURATION)): selector.NumberSelector(
                selector.NumberSelectorConfig(min=15, max=1800, step=5, unit_of_measurement="s", mode="box")
            ),
            vol.Optional(
                CONF_TEST_DURATION, default=defaults.get(CONF_TEST_DURATION, DEFAULT_TEST_DURATION)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=60, step=1, unit_of_measurement="s", mode="box")
            ),
            vol.Optional(
                CONF_AUTO_SILENCE, default=defaults.get(CONF_AUTO_SILENCE, DEFAULT_AUTO_SILENCE)
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_SKIP_SOURCE, default=defaults.get(CONF_SKIP_SOURCE, DEFAULT_SKIP_SOURCE)
            ): selector.BooleanSelector(),
        }
    )
    return vol.Schema(fields)


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    data = dict(user_input)
    data[CONF_Z2M_DEVICES] = [d.strip() for d in data.get(CONF_Z2M_DEVICES, []) if d and d.strip()]
    data[CONF_DURATION] = int(data.get(CONF_DURATION, DEFAULT_DURATION))
    data[CONF_TEST_DURATION] = int(data.get(CONF_TEST_DURATION, DEFAULT_TEST_DURATION))
    return data


def _validate(data: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not data.get(CONF_TRIGGERS):
        errors[CONF_TRIGGERS] = "no_triggers"
    elif not data.get(CONF_SIRENS) and not data.get(CONF_Z2M_DEVICES):
        errors["base"] = "no_sounders"
    return errors


class HeimanAlarmConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _clean(user_input)
            errors = _validate(data)
            if not errors:
                name = data.pop(CONF_NAME)
                return self.async_create_entry(title=name, data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(user_input or {}, include_name=True),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return HeimanAlarmOptionsFlow()


class HeimanAlarmOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _clean(user_input)
            errors = _validate(data)
            if not errors:
                return self.async_create_entry(data=data)
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=_schema(user_input or current, include_name=False),
            errors=errors,
        )
