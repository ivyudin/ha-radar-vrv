"""Интеграция Радар ВРВ (radar-vrv.ru)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import RadarVrvCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]

type RadarVrvConfigEntry = ConfigEntry[RadarVrvCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: RadarVrvConfigEntry) -> bool:
    coordinator = RadarVrvCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RadarVrvConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload_entry(hass: HomeAssistant, entry: RadarVrvConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
