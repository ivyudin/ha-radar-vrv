"""Бинарный датчик угрозы по региону."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import API_BASE, DOMAIN, MANUFACTURER, MODEL
from .coordinator import RadarVrvCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator: RadarVrvCoordinator = entry.runtime_data
    async_add_entities(
        RegionThreatSensor(coordinator, entry.entry_id, key)
        for key in coordinator.regions
    )


class RegionThreatSensor(CoordinatorEntity[RadarVrvCoordinator], BinarySensorEntity):
    """Включён, пока регион присутствует в /api/threats."""

    _attr_has_entity_name = True
    _attr_translation_key = "threat"
    _attr_icon = "mdi:alert-octagon-outline"

    def __init__(
        self,
        coordinator: RadarVrvCoordinator,
        entry_id: str,
        region_key: str,
    ) -> None:
        super().__init__(coordinator)
        self._region_key = region_key
        self._attr_unique_id = f"{entry_id}_{region_key}_threat"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id, "region", region_key)},
            name=coordinator.region_name(region_key),
            manufacturer=MANUFACTURER,
            model=MODEL,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=API_BASE,
        )

    @property
    def is_on(self) -> bool:
        data = self.coordinator.data
        return bool(data) and self._region_key in data.threats

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attributes: dict[str, Any] = {"region_key": self._region_key}
        data = self.coordinator.data
        if not data:
            return attributes

        threat = data.threats.get(self._region_key)
        if threat:
            attributes.update(
                level=threat.level,
                threat_type=threat.kind,
                since=threat.time,
                latitude=threat.lat,
                longitude=threat.lon,
                color=threat.color,
            )

        feed = data.feeds.get(self._region_key)
        if feed:
            attributes["feed_available"] = feed.feed_available
            event = feed.last_event
            if event:
                attributes["last_event"] = event.text
                attributes["last_event_time"] = event.time
        return attributes
