"""Tests mit echten, am 28.12.2026 gespeicherten Antworten."""

from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.darts_wm.api import (
    DartsApi,
    DartsApiError,
    apply_turn,
    parse_live,
    parse_tournament,
    parse_turn,
    pick_tournament,
)
from custom_components.darts_wm.const import DOMAIN
from custom_components.darts_wm.coordinator import next_interval

NOW = datetime(2026, 12, 28, 22, 8, tzinfo=UTC)
ENTITY = "sensor.darts_wm_"


@pytest.fixture
def api(load):
    """API mit gespeicherten Daten."""
    tournament = parse_tournament(load("tournament"))
    live = apply_turn(parse_live(load("live"), NOW), parse_turn(load("turn")))
    with (
        patch.object(DartsApi, "find_tournament", return_value="10873") as find,
        patch.object(DartsApi, "tournament", return_value=tournament) as plan,
        patch.object(DartsApi, "live", return_value=live) as live_mock,
    ):
        yield {"find": find, "tournament": plan, "live": live_mock}


@pytest.fixture
async def entry(hass, api, freezer):
    """Eingerichtete Integration während eines Spiels."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to(NOW)
    entry = MockConfigEntry(domain=DOMAIN, title="Darts-WM")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def test_live_values(load) -> None:
    """Stand, Statistik und Restpunkte."""
    live = apply_turn(parse_live(load("live"), NOW), parse_turn(load("turn")))
    assert (live.side1.sets, live.side2.sets) == (2, 1)
    assert (live.side1.average, live.side2.average) == (97.37, 94.88)
    assert live.side1.s180 == 5
    turn = parse_turn(load("turn"))
    remaining = (live.side1.remaining, live.side2.remaining)
    scorer = turn["scoringParticipant"]
    assert remaining[scorer] == turn["score"]
    assert remaining[1 - scorer] == turn["opponentScore"]


def test_new_leg_starts_at_501(load) -> None:
    """Ohne Aufnahme stehen beide auf 501."""
    live = apply_turn(parse_live(load("live"), NOW), None)
    assert (live.side1.remaining, live.side2.remaining) == (501, 501)
    assert live.throwing is None


def test_stale_and_empty_live(load) -> None:
    """Verwaiste oder fehlende Dokumente zählen nicht als live."""
    assert parse_live(load("live"), NOW + timedelta(hours=2)) is None
    assert parse_live([{"readTime": "x"}], NOW) is None
    with pytest.raises(DartsApiError):
        parse_live({"error": {}}, NOW)


def test_pick_tournament() -> None:
    """Im Januar bleibt die laufende WM gewählt, später die nächste."""

    def item(key, start, end, kind="1"):
        return {
            "id": key,
            "attributes": {
                "tournamentTypeID": kind,
                "startDate": start,
                "endDate": end,
            },
        }

    data = [
        {
            "data": [
                item("alt", "2025-12-11", "2026-01-03"),
                item("jetzt", "2026-12-11", "2027-01-03"),
                item("quali", "2026-12-28", "2026-12-28", "13"),
            ]
        },
        {"data": [item("neu", "2027-12-10", "2028-01-03")]},
    ]
    assert pick_tournament(data, date(2027, 1, 2)) == "jetzt"
    assert pick_tournament(data, date(2027, 1, 10)) == "jetzt"
    assert pick_tournament(data, date(2027, 6, 1)) == "neu"
    assert pick_tournament(data, date(2030, 1, 1)) == "neu"
    assert pick_tournament([{"data": []}], date(2027, 1, 1)) is None


def test_interval(load) -> None:
    """Schnell im Spiel, sonst sparsam."""
    plan = parse_tournament(load("tournament"))
    assert next_interval(plan, True, NOW) == timedelta(seconds=10)
    assert next_interval(plan, False, NOW) == timedelta(seconds=30)
    night = datetime(2026, 12, 29, 8, 0, tzinfo=UTC)
    assert next_interval(plan, False, night) == timedelta(minutes=15)
    before = datetime(2026, 12, 29, 12, 30, tzinfo=UTC)
    assert next_interval(plan, False, before) == timedelta(minutes=5)
    after = datetime(2027, 2, 1, tzinfo=UTC)
    assert next_interval(plan, False, after) == timedelta(minutes=15)


async def test_entities_live(hass, entry) -> None:
    """Alle Sensoren während eines Spiels."""
    assert hass.states.get("binary_sensor.darts_wm_live").state == "on"
    score = hass.states.get(f"{ENTITY}spielstand")
    assert score.state == "2:1"
    assert score.attributes["spieler_1"] == "Gian van Veen"
    assert score.attributes["kurz_2"] == "Gurney"
    assert score.attributes["saetze_zum_sieg"] == 4
    assert score.attributes["runde"] == "3. Runde"
    assert hass.states.get(f"{ENTITY}average_1").state == "97.37"
    assert hass.states.get(f"{ENTITY}180er_1").state == "5"
    assert hass.states.get(f"{ENTITY}letztes_ergebnis").state == "Humphries 4:0 Edhouse"
    following = hass.states.get(f"{ENTITY}naechstes_spiel")
    assert following.state == "2026-12-29T12:45:00+00:00"
    assert following.attributes["paarung"] == "Crabtree – Leung"
    today = hass.states.get(f"{ENTITY}spiele_heute")
    assert today.state == "6"
    assert [m["status"] for m in today.attributes["spiele"]] == ["beendet"] * 5 + [
        "läuft"
    ]
    assert today.attributes["spiele"][-1]["uhrzeit"] == "22:32"


async def test_match_end(hass, entry, api, freezer) -> None:
    """Nach dem Matchdart: Live aus, Ergebnis sofort nachgeladen."""
    calls = api["tournament"].call_count
    api["live"].return_value = None
    freezer.tick(timedelta(seconds=11))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("binary_sensor.darts_wm_live").state == "off"
    assert hass.states.get(f"{ENTITY}spielstand").state == "unknown"
    assert api["tournament"].call_count == calls + 1


async def test_short_outage_is_bridged(hass, entry, api) -> None:
    """Zwei Fehler überbrücken, beim dritten nicht verfügbar, danach erholt."""
    coordinator = entry.runtime_data
    good = api["live"].return_value
    api["live"].side_effect = DartsApiError("weg")
    states = []
    for _ in range(3):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        states.append(hass.states.get(f"{ENTITY}spielstand").state)
    assert states == ["2:1", "2:1", "unavailable"]
    api["live"].side_effect = None
    api["live"].return_value = good
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(f"{ENTITY}spielstand").state == "2:1"


async def test_flow(hass, api) -> None:
    """Einrichtung ohne Eingaben; bei Störung Fehlermeldung."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    api["find"].side_effect = DartsApiError("weg")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["errors"] == {"base": "cannot_connect"}
    api["find"].side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()


async def test_unload(hass, entry) -> None:
    """Sauber entladen."""
    assert await hass.config_entries.async_unload(entry.entry_id)
