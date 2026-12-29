"""Koordinator: holt Turnierplan und Live-Stand im passenden Takt."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import DartsApi, DartsApiError, DartsData, Match, Tournament
from .const import (
    DISCOVERY_TTL,
    DOMAIN,
    INTERVAL_IDLE,
    INTERVAL_LIVE,
    INTERVAL_WAITING,
    MAX_DELAY,
    MAX_SOFT_FAILURES,
    MAX_SOFT_OUTAGE,
    PRE_MATCH,
    SCHEDULE_TTL,
    SCHEDULE_TTL_WAITING,
)

_LOGGER = logging.getLogger(__name__)

type DartsConfigEntry = ConfigEntry[DartsCoordinator]


def is_due(match: Match, now: datetime) -> bool:
    """Spiel müsste gleich beginnen oder schon laufen."""
    return (
        not match.finished
        and match.start is not None
        and match.start - PRE_MATCH <= now <= match.start + MAX_DELAY
    )


def next_interval(tournament: Tournament, live: bool, now: datetime) -> timedelta:
    """Abstand bis zur nächsten Abfrage."""
    if live:
        return INTERVAL_LIVE
    if any(is_due(match, now) for match in tournament.matches):
        return INTERVAL_WAITING
    waits = [
        match.start - PRE_MATCH - now
        for match in tournament.matches
        if not match.finished and match.start and match.start - PRE_MATCH > now
    ]
    return max(INTERVAL_WAITING, min([INTERVAL_IDLE, *waits]))


class DartsCoordinator(DataUpdateCoordinator[DartsData]):
    """Hält den aktuellen Stand der Darts-WM."""

    config_entry: DartsConfigEntry

    def __init__(self, hass: HomeAssistant, entry: DartsConfigEntry) -> None:
        """Koordinator anlegen."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=INTERVAL_IDLE,
        )
        self.api = DartsApi(async_get_clientsession(hass))
        self._tournament_id: str | None = None
        self._discovered: datetime | None = None
        self._tournament: Tournament | None = None
        self._schedule_loaded: datetime | None = None
        self._failures = 0
        self._last_success: datetime | None = None

    async def _async_update_data(self) -> DartsData:
        now = dt_util.utcnow()
        try:
            data = await self._load(now)
        except DartsApiError as err:
            self._failures += 1
            # Einzelne Aussetzer überbrücken, damit die Anzeige nicht flackert.
            if self.data is not None and (
                self._failures < MAX_SOFT_FAILURES
                or (self._last_success and now - self._last_success < MAX_SOFT_OUTAGE)
            ):
                _LOGGER.debug("Abruf übersprungen: %s", err)
                return self.data
            raise UpdateFailed(str(err)) from err
        self._failures = 0
        self._last_success = now
        return data

    async def _load(self, now: datetime) -> DartsData:
        tournament = await self._load_schedule(now)
        was_live = self.data is not None and self.data.live is not None
        live = None
        if was_live or any(is_due(match, now) for match in tournament.matches):
            live = await self.api.live(tournament.id, now)
        if was_live and live is None:
            # Spiel gerade beendet: Ergebnis gleich nachladen.
            self._schedule_loaded = None
            tournament = await self._load_schedule(now)
        self.update_interval = next_interval(tournament, live is not None, now)
        return DartsData(
            tournament=tournament,
            live=live,
            matches_by_id={match.id: match for match in tournament.matches},
        )

    async def _load_schedule(self, now: datetime) -> Tournament:
        if (
            self._tournament_id is None
            or self._discovered is None
            or now - self._discovered > DISCOVERY_TTL
        ):
            self._tournament_id = await self.api.find_tournament(dt_util.now().date())
            self._discovered = now
        if (
            self._tournament is None
            or self._tournament.id != self._tournament_id
            or self._schedule_loaded is None
            or now - self._schedule_loaded >= self._schedule_ttl(now)
        ):
            self._tournament = await self.api.tournament(self._tournament_id)
            self._schedule_loaded = now
        return self._tournament

    def _schedule_ttl(self, now: datetime) -> timedelta:
        live = self.data is not None and self.data.live is not None
        waiting = self._tournament is not None and any(
            is_due(match, now) for match in self._tournament.matches
        )
        return SCHEDULE_TTL_WAITING if waiting and not live else SCHEDULE_TTL
