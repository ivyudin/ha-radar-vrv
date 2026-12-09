"""Разбор ответов API radar-vrv.ru. Без зависимостей от Home Assistant."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

MSK = timezone(timedelta(hours=3))

_UPDATED_FORMATS = ("%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S")
_THREAT_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
_KEY_RE = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")


@dataclass(frozen=True, slots=True)
class ThreatInfo:
    """Активная угроза по региону из /api/threats."""

    key: str
    name: str
    level: str
    kind: str
    time: str
    time_dt: datetime | None
    lat: float | None
    lon: float | None
    color: str | None


@dataclass(frozen=True, slots=True)
class EventInfo:
    """Одно событие из /api/region-events."""

    source: str
    text: str
    label: str
    time: str
    time_dt: datetime | None


@dataclass(slots=True)
class RegionFeed:
    """События одного региона; error заполняется, если запрос не удался."""

    events: tuple[EventInfo, ...] = ()
    feed_available: bool | None = None
    error: str | None = None

    @property
    def last_event(self) -> EventInfo | None:
        return self.events[0] if self.events else None


@dataclass(slots=True)
class Snapshot:
    """Снимок /api/threats."""

    updated: datetime | None = None
    updated_raw: str | None = None
    threats: dict[str, ThreatInfo] = field(default_factory=dict)
    names: dict[str, str] = field(default_factory=dict)
    fixations: tuple[dict[str, Any], ...] = ()
    pvo: tuple[dict[str, Any], ...] = ()
    sightings: tuple[dict[str, Any], ...] = ()
    clears: tuple[dict[str, Any], ...] = ()


def normalize_region_key(value: str) -> str:
    """Приводит ввод пользователя к виду ключа API: omskaya_oblast."""
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def is_valid_region_key(value: str) -> bool:
    return bool(_KEY_RE.match(value))


def split_region_keys(raw: str | list[str] | tuple[str, ...]) -> tuple[str, ...]:
    """Разбирает строку или список ключей, сохраняя порядок и убирая дубли."""
    parts = re.split(r"[,;\n]+", raw) if isinstance(raw, str) else list(raw)
    keys: list[str] = []
    for part in parts:
        key = normalize_region_key(part)
        if key and key not in keys:
            keys.append(key)
    return tuple(keys)


def _parse_datetime(value: Any, formats: tuple[str, ...]) -> datetime | None:
    if not isinstance(value, str):
        return None
    cleaned = value.replace("МСК", "").strip()
    for fmt in formats:
        try:
            return datetime.strptime(cleaned, fmt).replace(tzinfo=MSK)
        except ValueError:
            continue
    return None


def parse_updated(value: Any) -> datetime | None:
    """'09.12.2026 23:02 МСК' -> datetime в московском времени."""
    return _parse_datetime(value, _UPDATED_FORMATS)


def parse_iso(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=MSK)


def event_label(text: str) -> str:
    """'Омская область\\nОтбой опасности по БПЛА' -> 'Отбой опасности по БПЛА'."""
    lines = [line.strip() for line in str(text).splitlines() if line.strip()]
    if not lines:
        return ""
    return " ".join(lines[1:]) if len(lines) > 1 else lines[0]


def _coordinates(feature: dict[str, Any]) -> tuple[float | None, float | None]:
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict):
        return None, None
    coords = geometry.get("coordinates")
    if not isinstance(coords, (list, tuple)) or len(coords) < 2:
        return None, None
    try:
        return float(coords[1]), float(coords[0])
    except (TypeError, ValueError):
        return None, None


def _dicts(value: Any) -> tuple[dict[str, Any], ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, dict))


def parse_snapshot(payload: Any) -> Snapshot:
    """Разбирает /api/threats. Молча игнорирует неожиданный формат."""
    if not isinstance(payload, dict):
        return Snapshot()

    snapshot = Snapshot(
        updated=parse_updated(payload.get("updated")),
        updated_raw=payload.get("updated") if isinstance(payload.get("updated"), str) else None,
        fixations=_dicts(payload.get("fixations")),
        pvo=_dicts(payload.get("pvo")),
        sightings=_dicts(payload.get("sightings")),
        clears=_dicts(payload.get("clears")),
    )

    for feature in _dicts(payload.get("threats")):
        props = feature.get("properties")
        if not isinstance(props, dict):
            continue
        key = props.get("key")
        if not isinstance(key, str) or not key:
            continue
        lat, lon = _coordinates(feature)
        threats = snapshot.threats
        threats[key] = ThreatInfo(
            key=key,
            name=str(props.get("name") or key),
            level=str(props.get("level") or ""),
            kind=str(props.get("type") or ""),
            time=str(props.get("time") or ""),
            time_dt=_parse_datetime(props.get("time"), (_THREAT_TIME_FORMAT,)),
            lat=lat,
            lon=lon,
            color=props.get("color") if isinstance(props.get("color"), str) else None,
        )
        snapshot.names.setdefault(key, threats[key].name)

    for clear in snapshot.clears:
        key, name = clear.get("key"), clear.get("name")
        if isinstance(key, str) and key and isinstance(name, str) and name:
            snapshot.names.setdefault(key, name)

    return snapshot


def parse_region_events(payload: Any) -> RegionFeed:
    """Разбирает /api/region-events."""
    if not isinstance(payload, dict):
        return RegionFeed(error="invalid_payload")

    events: list[EventInfo] = []
    for item in _dicts(payload.get("events")):
        text = str(item.get("text") or "")
        events.append(
            EventInfo(
                source=str(item.get("source") or ""),
                text=text,
                label=event_label(text),
                time=str(item.get("time") or ""),
                time_dt=parse_iso(item.get("time")),
            )
        )

    available = payload.get("feed_available")
    return RegionFeed(
        events=tuple(events),
        feed_available=available if isinstance(available, bool) else None,
    )
