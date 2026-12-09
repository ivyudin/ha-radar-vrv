"""Настройка интеграции: регионы и интервал опроса."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

if TYPE_CHECKING:
    import probatio as vol
else:
    import voluptuous as vol

from .const import (
    API_REGION_EVENTS,
    CONF_REGIONS,
    CONF_SCAN_INTERVAL,
    DEFAULT_REGION,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    REQUEST_TIMEOUT,
    USER_AGENT,
)
from .parser import split_region_keys

_LOGGER = logging.getLogger(__name__)


def _schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_REGIONS, default=defaults.get(CONF_REGIONS, DEFAULT_REGION)
            ): str,
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): vol.All(
                vol.Coerce(int),
                vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
            ),
        }
    )


async def _async_check_regions(
    hass: HomeAssistant, keys: tuple[str, ...]
) -> tuple[str | None, str | None]:
    """Возвращает (код ошибки, проблемный регион)."""
    session = async_get_clientsession(hass)
    for key in keys:
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                async with session.get(
                    API_REGION_EVENTS,
                    params={"region_key": key},
                    headers={"User-Agent": USER_AGENT},
                ) as response:
                    if response.status == 400:
                        return "unknown_region", key
                    response.raise_for_status()
        except (ClientError, TimeoutError) as err:
            _LOGGER.warning("Проверка региона %s не удалась: %s", key, err)
            return "cannot_connect", None
    return None, None


def _entry_values(user_input: dict[str, Any]) -> dict[str, Any]:
    return {
        CONF_REGIONS: list(split_region_keys(user_input[CONF_REGIONS])),
        CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
    }


class RadarVrvConfigFlow(ConfigFlow, domain=DOMAIN):
    """Добавление интеграции."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}

        if user_input is not None:
            keys = split_region_keys(user_input[CONF_REGIONS])
            if not keys:
                errors["base"] = "no_regions"
            else:
                error, bad_key = await _async_check_regions(self.hass, keys)
                if error:
                    errors["base"] = error
                    if bad_key:
                        placeholders["region"] = bad_key
                else:
                    await self.async_set_unique_id(DOMAIN)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title="Радар ВРВ", data=_entry_values(user_input)
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=_schema(user_input or {}),
            errors=errors,
            description_placeholders=placeholders or None,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> RadarVrvOptionsFlow:
        return RadarVrvOptionsFlow()


class RadarVrvOptionsFlow(OptionsFlow):
    """Изменение регионов и интервала без пересоздания записи."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self.config_entry
        current = {**entry.data, **entry.options}
        defaults = {
            CONF_REGIONS: ", ".join(current.get(CONF_REGIONS) or ()),
            CONF_SCAN_INTERVAL: current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        }
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}

        if user_input is not None:
            keys = split_region_keys(user_input[CONF_REGIONS])
            if not keys:
                errors["base"] = "no_regions"
            else:
                error, bad_key = await _async_check_regions(self.hass, keys)
                if error:
                    errors["base"] = error
                    if bad_key:
                        placeholders["region"] = bad_key
                else:
                    return self.async_create_entry(
                        title="", data=_entry_values(user_input)
                    )

        return self.async_show_form(
            step_id="init",
            data_schema=_schema({**defaults, **(user_input or {})}),
            errors=errors,
            description_placeholders=placeholders or None,
        )
