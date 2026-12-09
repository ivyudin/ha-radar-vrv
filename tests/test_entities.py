from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.radar_vrv import binary_sensor as bs  # noqa: E402
from custom_components.radar_vrv import config_flow as cf  # noqa: E402
from custom_components.radar_vrv import sensor as se  # noqa: E402
from custom_components.radar_vrv.coordinator import RadarData  # noqa: E402
from custom_components.radar_vrv.parser import (  # noqa: E402
    parse_region_events,
    parse_snapshot,
)

THREATS = {
    "updated": "09.12.2026 23:02 МСК",
    "threats": [
        {
            "geometry": {"type": "Point", "coordinates": [39.2, 51.7]},
            "properties": {
                "key": "voronezhskaya_oblast",
                "name": "Воронежская область",
                "level": "danger",
                "type": "uav",
                "time": "2026-12-09 19:38:13",
                "color": "#FF8800",
            },
        },
        {
            "geometry": None,
            "properties": {
                "key": "adygeya_respublika",
                "name": "Республика Адыгея",
                "level": "danger",
                "type": "missile",
                "time": "2026-12-09 21:48:11",
            },
        },
    ],
    "pvo": [{"id": 255}, {"id": 256}],
    "clears": [
        {
            "event_type": "announced",
            "key": "omskaya_oblast",
            "name": "Омская область",
            "level": "danger",
            "type": "uav",
            "time": "2026-12-09 22:25:52",
        }
    ],
}

EVENTS = {
    "events": [
        {
            "source": "region_alert_history",
            "text": "Омская область\nОтбой опасности по БПЛА",
            "time": "2026-12-09T13:08:47+03:00",
        }
    ],
    "feed_available": True,
}


class FakeCoordinator:
    def __init__(self, data: RadarData | None) -> None:
        self.data = data
        self.last_update_success = True
        self.name = "radar_vrv"

    def region_name(self, key: str) -> str:
        if self.data:
            name = self.data.snapshot.names.get(key)
            if name:
                return name
        return key.replace("_", " ").capitalize()

    def async_add_listener(self, update_callback, context=None):
        return lambda: None


def make_data() -> RadarData:
    return RadarData(
        snapshot=parse_snapshot(THREATS),
        feeds={"omskaya_oblast": parse_region_events(EVENTS)},
    )


def test_threat_sensor_on_and_attributes():
    coordinator = FakeCoordinator(make_data())
    entity = bs.RegionThreatSensor(coordinator, "entry1", "voronezhskaya_oblast")
    assert entity.is_on is True
    attrs = entity.extra_state_attributes
    assert attrs["region_key"] == "voronezhskaya_oblast"
    assert attrs["level"] == "danger"
    assert attrs["threat_type"] == "uav"
    assert attrs["since"] == "2026-12-09 19:38:13"
    assert attrs["latitude"] == 51.7 and attrs["longitude"] == 39.2
    assert attrs["color"] == "#FF8800"
    assert "last_event" not in attrs
    assert entity.available is True
    assert entity.unique_id == "entry1_voronezhskaya_oblast_threat"


def test_threat_sensor_off_for_region_without_threat():
    coordinator = FakeCoordinator(make_data())
    entity = bs.RegionThreatSensor(coordinator, "entry1", "omskaya_oblast")
    assert entity.is_on is False
    attrs = entity.extra_state_attributes
    assert attrs["feed_available"] is True
    assert attrs["last_event"] == "Омская область\nОтбой опасности по БПЛА"
    assert attrs["last_event_time"] == "2026-12-09T13:08:47+03:00"
    assert "level" not in attrs


def test_entity_works_without_data():
    coordinator = FakeCoordinator(None)
    threat = bs.RegionThreatSensor(coordinator, "entry1", "omskaya_oblast")
    assert threat.is_on is False
    assert threat.extra_state_attributes == {"region_key": "omskaya_oblast"}
    event = se.RegionLastEventSensor(coordinator, "entry1", "omskaya_oblast")
    assert event.native_value is None
    assert event.extra_state_attributes == {"region_key": "omskaya_oblast"}


def test_region_name_from_snapshot_and_fallback():
    coordinator = FakeCoordinator(make_data())
    assert coordinator.region_name("voronezhskaya_oblast") == "Воронежская область"
    fallback = bs.RegionThreatSensor(coordinator, "entry1", "some_new_region")
    assert fallback.device_info["name"] == "Some new region"


def test_last_event_sensor():
    coordinator = FakeCoordinator(make_data())
    entity = se.RegionLastEventSensor(coordinator, "entry1", "omskaya_oblast")
    assert entity.native_value == "Отбой опасности по БПЛА"
    attrs = entity.extra_state_attributes
    assert attrs["source"] == "region_alert_history"
    assert attrs["event_time"] == "2026-12-09T13:08:47+03:00"


def test_active_threats_sensor():
    coordinator = FakeCoordinator(make_data())
    entity = se.ActiveThreatsSensor(coordinator, "entry1")
    assert entity.native_value == 2
    attrs = entity.extra_state_attributes
    assert attrs["updated"] == "09.12.2026 23:02 МСК"
    assert attrs["regions"] == ["adygeya_respublika", "voronezhskaya_oblast"]
    assert attrs["by_type"] == {"uav": 1, "missile": 1}
    assert attrs["by_level"] == {"danger": 2}
    assert attrs["pvo_events"] == 2


def test_updated_sensor():
    coordinator = FakeCoordinator(make_data())
    entity = se.UpdatedSensor(coordinator, "entry1")
    assert entity.native_value.year == 2026
    assert entity.extra_state_attributes == {"raw": "09.12.2026 23:02 МСК"}


def test_config_flow_schema_and_values():
    schema = cf._schema({})
    validated = schema(
        {"regions": "omskaya-oblast, Voronezhskaya_Oblast", "scan_interval": "120"}
    )
    assert cf._entry_values(validated) == {
        "regions": ["omskaya_oblast", "voronezhskaya_oblast"],
        "scan_interval": 120,
    }


def test_config_flow_schema_rejects_short_interval():
    import voluptuous as vol

    schema = cf._schema({})
    try:
        schema({"regions": "omskaya_oblast", "scan_interval": 5})
    except vol.Invalid:
        pass
    else:  # pragma: no cover
        raise AssertionError("интервал меньше минимума должен отвергаться")
