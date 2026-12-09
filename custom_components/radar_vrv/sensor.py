"""Сенсоры: последнее событие по региону и сводка по всем угрозам."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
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
    entities: list[SensorEntity] = [
        RegionLastEventSensor(coordinator, entry.entry_id, key)
        for key in coordinator.regions
    ]
    entities.extend(
        [
            ActiveThreatsSensor(coordinator, entry.entry_id),
            UpdatedSensor(coordinator, entry.entry_id),
        ]
    )
    async_add_entities(entities)


def _region_device(coordinator: RadarVrvCoordinator, entry_id: str, key: str) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id, "region", key)},
        name=coordinator.region_name(key),
        manufacturer=MANUFACTURER,
        model=MODEL,
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=API_BASE,
    )


def _global_device(entry_id: str) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id, "global")},
        name=MODEL,
        manufacturer=MANUFACTURER,
        model=MODEL,
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=API_BASE,
    )


class RegionLastEventSensor(CoordinatorEntity[RadarVrvCoordinator], SensorEntity):
    """Текст самого свежего события из /api/region-events."""

    _attr_has_entity_name = True
    _attr_translation_key = "last_event"
    _attr_icon = "mdi:message-alert-outline"

    def __init__(
        self,
        coordinator: RadarVrvCoordinator,
        entry_id: str,
        region_key: str,
    ) -> None:
        super().__init__(coordinator)
        self._region_key = region_key
        self._attr_unique_id = f"{entry_id}_{region_key}_last_event"
        self._attr_device_info = _region_device(coordinator, entry_id, region_key)

    @property
    def _feed(self):
        data = self.coordinator.data
        return data.feeds.get(self._region_key) if data else None

    @property
    def native_value(self) -> str | None:
        feed = self._feed
        event = feed.last_event if feed else None
        return event.label or None if event else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attributes: dict[str, Any] = {"region_key": self._region_key}
        feed = self._feed
        if not feed:
            return attributes
        attributes["feed_available"] = feed.feed_available
        event = feed.last_event
        if event:
            attributes.update(
                text=event.text,
                event_time=event.time,
                source=event.source,
            )
        return attributes


class ActiveThreatsSensor(CoordinatorEntity[RadarVrvCoordinator], SensorEntity):
    """Сколько регионов сейчас в статусе угрозы."""

    _attr_has_entity_name = True
    _attr_translation_key = "active_threats"
    _attr_icon = "mdi:radar"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: RadarVrvCoordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id}_active_threats"
        self._attr_device_info = _global_device(entry_id)

    @property
    def native_value(self) -> int | None:
        data = self.coordinator.data
        return len(data.threats) if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        attributes: dict[str, Any] = {}
        if not data:
            return attributes
        snapshot = data.snapshot
        attributes["updated"] = snapshot.updated_raw
        attributes["regions"] = sorted(data.threats)
        attributes["by_type"] = _count_by(data.threats, "kind")
        attributes["by_level"] = _count_by(data.threats, "level")
        attributes["pvo_events"] = len(snapshot.pvo)
        return attributes


class UpdatedSensor(CoordinatorEntity[RadarVrvCoordinator], SensorEntity):
    """Время последнего обновления данных на сайте."""

    _attr_has_entity_name = True
    _attr_translation_key = "updated"
    _attr_icon = "mdi:clock-check-outline"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: RadarVrvCoordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id}_updated"
        self._attr_device_info = _global_device(entry_id)

    @property
    def native_value(self):
        data = self.coordinator.data
        return data.snapshot.updated if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        if not data or not data.snapshot.updated_raw:
            return {}
        return {"raw": data.snapshot.updated_raw}


def _count_by(threats: dict[str, Any], attribute: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for threat in threats.values():
        value = getattr(threat, attribute, "") or "unknown"
        counts[value] = counts.get(value, 0) + 1
    return counts
