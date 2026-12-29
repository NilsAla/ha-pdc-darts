"""Zugriff auf die öffentlichen Daten des PDC-Match-Centres."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import FIRESTORE_URL, LIVE_STALE, TOURNAMENTS_URL, WORLD_CHAMPIONSHIP_TYPE

TIMEOUT = ClientTimeout(total=15)


class DartsApiError(Exception):
    """Die Datenquelle ist nicht erreichbar oder liefert Unerwartetes."""


@dataclass(slots=True, frozen=True)
class Player:
    """Ein Spieler."""

    name: str
    short: str
    country: str | None = None


@dataclass(slots=True, frozen=True)
class Match:
    """Ein Spiel aus dem Turnierplan."""

    id: str
    stage: str
    sets_total: int
    start: datetime | None
    finished: bool
    player1: Player | None
    player2: Player | None
    score1: int
    score2: int

    @property
    def result(self) -> str:
        """Ergebnis als Text, z. B. 'Humphries 4:0 Edhouse'."""
        return (
            f"{short(self.player1)} {self.score1}:{self.score2} {short(self.player2)}"
        )

    @property
    def pairing(self) -> str:
        """Paarung als Text."""
        return f"{short(self.player1)} – {short(self.player2)}"


@dataclass(slots=True, frozen=True)
class Tournament:
    """Das Turnier mit allen Spielen."""

    id: str
    name: str
    matches: tuple[Match, ...] = ()


@dataclass(slots=True, frozen=True)
class Side:
    """Live-Werte einer Seite."""

    sets: int = 0
    legs: int = 0
    remaining: int | None = None
    average: float | None = None
    s180: int = 0
    s140: int = 0
    s100: int = 0
    checkout_pct: float | None = None
    high_checkout: int | None = None


@dataclass(slots=True, frozen=True)
class Live:
    """Der aktuelle Stand des laufenden Spiels."""

    id: str
    name1: str
    name2: str
    current_set: int
    current_leg: int
    side1: Side
    side2: Side
    updated: datetime
    # 1 oder 2: wer als Nächstes wirft
    throwing: int | None = None
    last_score: int | None = None


@dataclass(slots=True)
class DartsData:
    """Alles, was die Sensoren brauchen."""

    tournament: Tournament
    live: Live | None = None
    matches_by_id: dict[str, Match] = field(default_factory=dict)

    @property
    def live_match(self) -> Match | None:
        """Turnierplan-Eintrag zum laufenden Spiel."""
        return self.matches_by_id.get(self.live.id) if self.live else None


def short(player: Player | None) -> str:
    """Nachname oder 'offen'."""
    return player.short if player else "offen"


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _opt_int(value: Any) -> int | None:
    return None if value is None else _int(value)


def _opt_float(value: Any) -> float | None:
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def parse_time(value: str) -> datetime:
    """Zeitstempel mit Zeitzone einlesen."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def decode(value: dict[str, Any]) -> Any:
    """Firestore-Wert in einen normalen Python-Wert umwandeln."""
    kind, raw = next(iter(value.items()))
    if kind == "integerValue":
        return int(raw)
    if kind == "mapValue":
        return {k: decode(v) for k, v in raw.get("fields", {}).items()}
    if kind == "arrayValue":
        return [decode(v) for v in raw.get("values", [])]
    if kind == "nullValue":
        return None
    return raw


def decode_fields(document: dict[str, Any]) -> dict[str, Any]:
    """Alle Felder eines Firestore-Dokuments umwandeln."""
    return {k: decode(v) for k, v in document.get("fields", {}).items()}


def _parse_player(raw: dict[str, Any] | None) -> Player | None:
    if not raw:
        return None
    first = (raw.get("firstName") or "").strip()
    last = (raw.get("lastName") or "").strip()
    name = f"{first} {last}".strip()
    return Player(name, last or name, raw.get("countryCode")) if name else None


def parse_tournament(payload: dict[str, Any]) -> Tournament:
    """Turnierplan einlesen."""
    try:
        attributes = payload["data"]["attributes"]
        matches = []
        for stage in attributes.get("stages") or []:
            stage_name = (stage.get("stage") or {}).get("name") or ""
            for raw in stage.get("fixtures") or []:
                start = None
                if raw.get("startDate") and raw.get("startTime"):
                    # Zeiten kommen ohne Zone und sind UTC.
                    start = parse_time(f"{raw['startDate']}T{raw['startTime']}")
                matches.append(
                    Match(
                        id=str(raw["fixtureID"]),
                        stage=stage_name,
                        sets_total=_int(stage.get("numberOfSets")),
                        start=start,
                        finished=raw.get("status") == "Result",
                        player1=_parse_player(raw.get("participant1")),
                        player2=_parse_player(raw.get("participant2")),
                        score1=_int(raw.get("participant1Score")),
                        score2=_int(raw.get("participant2Score")),
                    )
                )
        far = datetime.max.replace(tzinfo=UTC)
        matches.sort(key=lambda m: (m.start or far, m.id))
        return Tournament(
            str(attributes["tournamentID"]), attributes["name"], tuple(matches)
        )
    except (KeyError, TypeError, ValueError, AttributeError) as err:
        raise DartsApiError(f"Turnierplan nicht lesbar: {err!r}") from err


def pick_tournament(payloads: list[dict[str, Any]], today: date) -> str | None:
    """Laufende oder nächste WM wählen, sonst die zuletzt gespielte."""
    found: dict[str, tuple[date, date]] = {}
    for payload in payloads:
        for item in payload.get("data") or []:
            attributes = item.get("attributes") or {}
            if str(attributes.get("tournamentTypeID")) != WORLD_CHAMPIONSHIP_TYPE:
                continue
            try:
                found[str(item["id"])] = (
                    date.fromisoformat(attributes["startDate"]),
                    date.fromisoformat(attributes["endDate"]),
                )
            except (KeyError, TypeError, ValueError):
                continue
    if not found:
        return None
    # Nach dem Finale bleibt das Turnier noch zwei Wochen stehen.
    current = {k: v for k, v in found.items() if v[1] >= today - timedelta(days=14)}
    if current:
        return min(current, key=lambda k: current[k][0])
    return max(found, key=lambda k: found[k][0])


def _parse_side(fields: dict[str, Any], key: str) -> Side:
    stats = (fields.get("stats") or {}).get(key) or {}
    return Side(
        sets=_int((fields.get("setScore") or {}).get(key)),
        legs=_int((fields.get("legScore") or {}).get(key)),
        average=_opt_float(stats.get("average3Darts")),
        s180=_int(stats.get("scores180s")),
        s140=_int(stats.get("scores140sPlus")),
        s100=_int(stats.get("scores100sPlus")),
        checkout_pct=_opt_float(stats.get("checkoutPercentage")),
        high_checkout=_opt_int(stats.get("highestCheckout")),
    )


def _documents(rows: Any) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        raise DartsApiError("Unerwartete Antwort der Live-Daten")
    return [row["document"] for row in rows if "document" in row]


def parse_live(rows: Any, now: datetime) -> Live | None:
    """Aus der Abfrage das zuletzt aktualisierte laufende Spiel holen."""
    documents = [
        (parse_time(doc["updateTime"]), doc)
        for doc in _documents(rows)
        if now - parse_time(doc["updateTime"]) <= LIVE_STALE
    ]
    if not documents:
        return None
    updated, document = max(documents, key=lambda item: item[0])
    fields = decode_fields(document)
    return Live(
        id=document["name"].rsplit("/", 1)[-1],
        name1=fields.get("home") or "",
        name2=fields.get("away") or "",
        current_set=_int(fields.get("currentSet"), 1),
        current_leg=_int(fields.get("currentLeg"), 1),
        side1=_parse_side(fields, "home"),
        side2=_parse_side(fields, "away"),
        updated=updated,
    )


def parse_turns(rows: Any) -> list[dict[str, Any]]:
    """Letzte Aufnahmen des Legs, neueste zuerst."""
    return [decode_fields(document) for document in _documents(rows)]


class DartsApi:
    """Kleiner Client für Turnierplan und Live-Stand."""

    def __init__(self, session: ClientSession) -> None:
        """Client anlegen."""
        self._session = session

    async def _request(self, method: str, url: str, **kwargs: Any) -> Any:
        try:
            async with self._session.request(
                method, url, timeout=TIMEOUT, **kwargs
            ) as response:
                response.raise_for_status()
                return await response.json(content_type=None)
        except (TimeoutError, ClientError, ValueError) as err:
            raise DartsApiError(f"Abruf fehlgeschlagen: {err!r}") from err

    async def find_tournament(self, today: date) -> str:
        """ID der aktuellen Darts-WM ermitteln."""
        payloads = await asyncio.gather(
            *(
                self._request(
                    "GET",
                    TOURNAMENTS_URL,
                    params={"seasonID": str(season), "page.size": "1000"},
                )
                for season in (today.year - 1, today.year)
            )
        )
        if tournament_id := pick_tournament(list(payloads), today):
            return tournament_id
        raise DartsApiError("Keine Darts-WM im Kalender gefunden")

    async def tournament(self, tournament_id: str) -> Tournament:
        """Turnierplan laden."""
        return parse_tournament(
            await self._request("GET", f"{TOURNAMENTS_URL}{tournament_id}")
        )

    async def _query(self, parent: str, query: dict[str, Any]) -> Any:
        return await self._request(
            "POST",
            f"{FIRESTORE_URL}{parent}:runQuery",
            json={"structuredQuery": query},
        )

    async def live(self, tournament_id: str, now: datetime) -> Live | None:
        """Laufendes Spiel samt Restpunkten laden."""
        live = parse_live(
            await self._query(
                tournament_id,
                {
                    "from": [{"collectionId": "matches"}],
                    "where": {
                        "fieldFilter": {
                            "field": {"fieldPath": "status"},
                            "op": "EQUAL",
                            "value": {"stringValue": "O"},
                        }
                    },
                },
            ),
            now,
        )
        if live is None:
            return None
        turns = parse_turns(
            await self._query(
                f"{tournament_id}/matches/{live.id}/sets/{live.current_set}"
                f"/legs/{live.current_leg}",
                {
                    "from": [{"collectionId": "turns"}],
                    "orderBy": [
                        {
                            "field": {"fieldPath": "globalTurnIndex"},
                            "direction": "DESCENDING",
                        }
                    ],
                    "limit": 2,
                },
            )
        )
        return apply_turn(live, turns)


def in_progress(turn: dict[str, Any]) -> bool:
    """Aufnahme angelegt, aber noch nicht zu Ende geworfen."""
    return (
        _int(turn.get("dartsThrown"), 3) < 3
        and not turn.get("isBust")
        and not turn.get("isCheckout")
    )


def apply_turn(live: Live, turns: list[dict[str, Any]]) -> Live:
    """Restpunkte und Werfer aus den letzten Aufnahmen übernehmen, neueste zuerst."""
    remaining = [501, 501]
    throwing = None
    if turns:
        turn = turns[0]
        scorer = 1 if turn.get("scoringParticipant") == 1 else 0
        remaining[scorer] = _int(turn.get("score"), 501)
        remaining[1 - scorer] = _int(turn.get("opponentScore"), 501)
        # Die Quelle nennt als "active" immer den Gegner, auch solange noch geworfen wird.
        throwing = (scorer if in_progress(turn) else 1 - scorer) + 1
    last_score = next(
        (_opt_int(turn.get("turnScore")) for turn in turns if not in_progress(turn)),
        None,
    )
    return replace(
        live,
        side1=replace(live.side1, remaining=remaining[0]),
        side2=replace(live.side2, remaining=remaining[1]),
        throwing=throwing,
        last_score=last_score,
    )
