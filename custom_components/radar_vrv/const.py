"""Константы интеграции Радар ВРВ."""

from __future__ import annotations

DOMAIN = "radar_vrv"

API_BASE = "https://radar-vrv.ru"
API_THREATS = f"{API_BASE}/api/threats"
API_REGION_EVENTS = f"{API_BASE}/api/region-events"

CONF_REGIONS = "regions"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_SCAN_INTERVAL = 60
MIN_SCAN_INTERVAL = 30
MAX_SCAN_INTERVAL = 3600
REQUEST_TIMEOUT = 20

MANUFACTURER = "radar-vrv.ru"
MODEL = "Радар ВРВ"

USER_AGENT = "Home Assistant radar_vrv/0.1"

DEFAULT_REGION = "omskaya_oblast"
