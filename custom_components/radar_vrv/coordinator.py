"""Загрузка данных radar-vrv.ru в Home Assistant."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    API_REGION_EVENTS,
    API_THREATS,
    CONF_REGIONS,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    REQUEST_TIMEOUT,
    USER_AGENT,
)
from .parser import RegionFeed, Snapshot, parse_region_events, parse_snapshot

_LOGGER = logging.getLogger(__name__)

_HEADERS = {"User-Agent": USER_AGENT}


@dataclass(slots=True)
class RadarData:
    """Снимок угроз плюс лента событий по каждому региону."""

    snapshot: Snapshot
    feeds: dict[str, RegionFeed]

    @property
    def threats(self) -> dict[str, Any]:
        return self.snapshot.threats


class RadarVrvCoordinator(DataUpdateCoordinator[RadarData]):
    """Опрашивает /api/threats и /api/region-events."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        config = {**entry.data, **entry.options}
        self.regions: tuple[str, ...] = tuple(config.get(CONF_REGIONS) or ())
        interval = int(config.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=interval),
        )
        self._session = async_get_clientsession(hass)

    def region_name(self, key: str) -> str:
        if self.data:
            name = self.data.snapshot.names.get(key)
            if name:
                return name
        return key.replace("_", " ").capitalize()

    async def _async_update_data(self) -> RadarData:
        snapshot = await self._async_fetch_snapshot()
        feeds = await self._async_fetch_feeds()
        return RadarData(snapshot=snapshot, feeds=feeds)

    async def _async_fetch_snapshot(self) -> Snapshot:
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                async with self._session.get(API_THREATS, headers=_HEADERS) as response:
                    response.raise_for_status()
                    payload = await response.json(content_type=None)
        except (ClientError, TimeoutError) as err:
            raise UpdateFailed(f"/api/threats недоступен: {err}") from err
        except ValueError as err:
            raise UpdateFailed(f"/api/threats вернул некорректный JSON: {err}") from err
        return parse_snapshot(payload)

    async def _async_fetch_feeds(self) -> dict[str, RegionFeed]:
        results = await asyncio.gather(
            *(self._async_fetch_feed(key) for key in self.regions)
        )
        previous = self.data.feeds if self.data else {}
        feeds: dict[str, RegionFeed] = {}
        for key, result in zip(self.regions, results, strict=True):
            if isinstance(result, RegionFeed) and result.error is None:
                feeds[key] = result
                continue
            cached = previous.get(key)
            if cached is not None:
                _LOGGER.debug("События региона %s не обновились: %s", key, result.error)
                feeds[key] = cached
            else:
                feeds[key] = (
                    result if isinstance(result, RegionFeed) else RegionFeed(error=str(result))
                )
        return feeds

    async def _async_fetch_feed(self, key: str) -> RegionFeed:
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                async with self._session.get(
                    API_REGION_EVENTS,
                    params={"region_key": key},
                    headers=_HEADERS,
                ) as response:
                    if response.status == 400:
                        return RegionFeed(error="unknown_region")
                    response.raise_for_status()
                    payload = await response.json(content_type=None)
        except (ClientError, TimeoutError) as err:
            return RegionFeed(error=str(err))
        except ValueError as err:
            return RegionFeed(error=f"invalid_json: {err}")
        return parse_region_events(payload)
