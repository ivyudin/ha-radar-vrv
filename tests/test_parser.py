from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_parser():
    spec = importlib.util.spec_from_file_location(
        "radar_vrv_parser", ROOT / "custom_components" / "radar_vrv" / "parser.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


parser = _load_parser()
MSK = timezone(timedelta(hours=3))

THREATS_PAYLOAD = {
    "updated": "09.12.2026 23:02 МСК",
    "threats": [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [39.2, 51.7]},
            "properties": {
                "color": "#FF8800",
                "key": "voronezhskaya_oblast",
                "level": "danger",
                "name": "Воронежская область",
                "time": "2026-12-09 19:38:13",
                "type": "uav",
            },
        },
        {
            "type": "Feature",
            "geometry": None,
            "properties": {
                "key": "adygeya_respublika",
                "level": "danger",
                "name": "Республика Адыгея",
                "time": "2026-12-09 21:48:11",
                "type": "uav",
            },
        },
    ],
    "fixations": [],
    "pvo": [{"id": 255, "lat": 44.7, "lon": 39.8, "point": "Белореченский район",
             "region": "Краснодарский край", "time": "2026-12-09 22:14:33"}],
    "sightings": [],
    "clears": [
        {"event_type": "announced", "key": "omskaya_oblast", "level": "danger",
         "name": "Омская область", "time": "2026-12-09 22:25:52", "type": "uav"},
        {"event_type": "cleared", "key": "penzenskaya_oblast", "level": "danger",
         "name": "Пензенская область", "time": "2026-12-09 15:34:44", "type": "missile"},
    ],
}

REGION_EVENTS_PAYLOAD = {
    "events": [
        {"source": "region_alert_history",
         "text": "Омская область\nОтбой опасности по БПЛА",
         "time": "2026-12-09T13:08:47+03:00"},
        {"source": "history",
         "text": "Опасность по БПЛА",
         "time": "2026-12-09T10:29:31+03:00"},
    ],
    "feed_available": True,
    "limit": 5,
    "period": "all_available",
    "region": "omskaya_oblast",
    "timezone": "Europe/Moscow",
}


def test_parse_snapshot_threats():
    snapshot = parser.parse_snapshot(THREATS_PAYLOAD)
    assert set(snapshot.threats) == {"voronezhskaya_oblast", "adygeya_respublika"}
    threat = snapshot.threats["voronezhskaya_oblast"]
    assert threat.lat == 51.7
    assert threat.lon == 39.2
    assert threat.kind == "uav"
    assert threat.level == "danger"
    assert threat.color == "#FF8800"


def test_geometry_null_yields_no_coordinates():
    threat = parser.parse_snapshot(THREATS_PAYLOAD).threats["adygeya_respublika"]
    assert threat.lat is None and threat.lon is None
    assert threat.name == "Республика Адыгея"


def test_updated_parsed_as_msk():
    snapshot = parser.parse_snapshot(THREATS_PAYLOAD)
    assert snapshot.updated == datetime(2026, 12, 9, 23, 2, tzinfo=MSK)
    assert snapshot.updated_raw == "09.12.2026 23:02 МСК"


def test_threat_time_parsed_as_msk():
    threat = parser.parse_snapshot(THREATS_PAYLOAD).threats["voronezhskaya_oblast"]
    assert threat.time_dt == datetime(2026, 12, 9, 19, 38, 13, tzinfo=MSK)


def test_names_collected_from_clears():
    snapshot = parser.parse_snapshot(THREATS_PAYLOAD)
    assert snapshot.names["omskaya_oblast"] == "Омская область"
    assert snapshot.names["penzenskaya_oblast"] == "Пензенская область"
    assert snapshot.names["voronezhskaya_oblast"] == "Воронежская область"


def test_lists_passed_through():
    snapshot = parser.parse_snapshot(THREATS_PAYLOAD)
    assert len(snapshot.pvo) == 1 and snapshot.pvo[0]["id"] == 255
    assert snapshot.fixations == ()
    assert len(snapshot.clears) == 2


def test_missing_key_or_broken_items_are_skipped():
    payload = {
        "threats": [
            {"properties": {"name": "без ключа"}},
            {"properties": {"key": "x", "name": "X"}},
            "garbage",
            {"properties": None},
        ],
        "clears": "not-a-list",
    }
    snapshot = parser.parse_snapshot(payload)
    assert set(snapshot.threats) == {"x"}
    assert snapshot.clears == ()


def test_empty_and_invalid_payloads():
    for payload in ({}, None, [], "oops"):
        snapshot = parser.parse_snapshot(payload)
        assert snapshot.threats == {}
        assert snapshot.updated is None


def test_parse_region_events():
    feed = parser.parse_region_events(REGION_EVENTS_PAYLOAD)
    assert feed.feed_available is True
    assert len(feed.events) == 2
    assert feed.last_event.label == "Отбой опасности по БПЛА"
    assert feed.last_event.source == "region_alert_history"
    assert feed.last_event.time_dt == datetime(2026, 12, 9, 13, 8, 47, tzinfo=MSK)
    assert feed.events[1].label == "Опасность по БПЛА"


def test_region_events_empty():
    feed = parser.parse_region_events({"events": [], "feed_available": False})
    assert feed.events == ()
    assert feed.last_event is None
    assert feed.feed_available is False


def test_region_events_invalid_payload():
    feed = parser.parse_region_events(None)
    assert feed.events == ()
    assert feed.error == "invalid_payload"


def test_event_label_variants():
    assert parser.event_label("") == ""
    assert parser.event_label("Одна строка") == "Одна строка"
    assert parser.event_label("Регион\n\nСтрока 2") == "Строка 2"
    assert parser.event_label("Регион\nОтбой\nопасности") == "Отбой опасности"


def test_normalize_region_key():
    assert parser.normalize_region_key("Omskaya-Oblast") == "omskaya_oblast"
    assert parser.normalize_region_key("  омская область ") == ""  # кириллица не ключ
    assert parser.normalize_region_key("omskaya_oblast") == "omskaya_oblast"


def test_split_region_keys():
    assert parser.split_region_keys("omskaya-oblast, voronezhskaya_oblast;omskaya_oblast") == (
        "omskaya_oblast",
        "voronezhskaya_oblast",
    )
    assert parser.split_region_keys(["Omskaya Oblast", "krasnodarskiy-kray"]) == (
        "omskaya_oblast",
        "krasnodarskiy_kray",
    )
    assert parser.split_region_keys("") == ()


def test_is_valid_region_key():
    assert parser.is_valid_region_key("omskaya_oblast")
    assert not parser.is_valid_region_key("omskaya_oblast!")
    assert not parser.is_valid_region_key("Омская область")
