"""Holds from other integrations: inform_start / inform_end / get_rooms end to end."""

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from homeassistant.components.light import LightEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.room_routines.const import DOMAIN, EVENT_ROOMS_CHANGED
from custom_components.room_routines.core.periods import default_schedule
from custom_components.room_routines.core.serial import schedule_to

PLAY, IRIS, CIRCUIT = "light.office_play", "light.office_iris", "light.office_circuit"
LOOSE = "light.garden"
STATUS = "sensor.office_routine_status"
MODE = "select.office_routine_mode"
CALL = "binary_sensor.in_a_call"
MONDAY_10 = "2026-09-28 07:00:00+00:00"  # 10:00 in Helsinki
FEATURES = {"supported_features": LightEntityFeature.TRANSITION}
FOCUS = {"on": True, "brightness_pct": 40, "color_temp_kelvin": 5000}
PURPLE = {"on": True, "brightness_pct": 100, "rgb": [102, 0, 255]}
GREEN = {"rgb_color": [0, 255, 0], "brightness_pct": 100}


@pytest.fixture(autouse=True)
async def morning(hass: HomeAssistant, helsinki, freezer):
    freezer.move_to(MONDAY_10)


async def setup(hass: HomeAssistant, mode: str, **over) -> MockConfigEntry:
    for light in (PLAY, IRIS, CIRCUIT, LOOSE):
        hass.states.async_set(light, "off", FEATURES)
    hass.states.async_set(CALL, "off")
    room = {
        "name": "Office", "area_id": None, "lights": [PLAY, IRIS, CIRCUIT], "triggers": [], "holds": [],
        "threshold_lux": None, "timeout_s": 300, "cooldown_s": 30, "drift_s": 90, "fade_out_s": 15,
        "powered_by": {PLAY: CIRCUIT},
        "looks": {"Morning": {"lights": {PLAY: FOCUS, IRIS: FOCUS}}},
        "signals": [{"name": "In a call", "when": {"entity": CALL, "state": "on"}, "lights": {IRIS: PURPLE}}],
    }
    room.update(over)
    entry = MockConfigEntry(domain=DOMAIN, title="Room Routines", data={},
                            options={**schedule_to(default_schedule()), "rooms": {"office": room}})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call("select", "select_option", {"entity_id": MODE, "option": mode}, blocking=True)
    await hass.async_block_till_done()
    return entry


async def start(hass: HomeAssistant, **data) -> dict | None:
    data = {"source": "alerts.washer", "name": "Washing done", "lights": {IRIS: GREEN}, **data}
    response = await hass.services.async_call(DOMAIN, "inform_start", data, blocking=True, return_response=True)
    await hass.async_block_till_done()
    return response


async def end(hass: HomeAssistant, source: str = "alerts.washer") -> None:
    await hass.services.async_call(DOMAIN, "inform_end", {"source": source}, blocking=True)
    await hass.async_block_till_done()


def runner(hass: HomeAssistant):
    return hass.config_entries.async_entries(DOMAIN)[0].runtime_data.rooms["office"]


async def test_a_hold_shows_in_a_room_that_is_off_and_gives_the_light_back(hass, lights):
    await setup(hass, "off")
    hass.states.async_set(IRIS, "on", {"brightness": 51, "color_temp_kelvin": 2700, **FEATURES})
    response = await start(hass, flash=True)
    assert response == {"rooms": {"office": [IRIS]}}
    colour, flash = lights.of("turn_on")[-2:]
    assert colour["entity_id"] == IRIS and colour["rgb_color"] == [0, 255, 0]
    assert flash == {"entity_id": IRIS, "flash": "short"}
    assert runner(hass).room.signal_status() == [{"name": "Washing done", "source": "alerts.washer", "lights": [IRIS]}]
    calls = len(lights.calls)
    await start(hass, flash=True)  # the same again: nothing sent
    assert len(lights.calls) == calls
    await end(hass)
    back = lights.of("turn_on")[-1]
    assert back["entity_id"] == IRIS and back["brightness_pct"] == 20 and back["color_temp_kelvin"] == 2700
    assert not runner(hass).room.held


async def test_lights_in_no_room_and_power_circuits_are_refused(hass, lights):
    await setup(hass, "live")
    with pytest.raises(ServiceValidationError, match="in no Room Routines room"):
        await start(hass, lights={IRIS: GREEN, LOOSE: GREEN})
    with pytest.raises(ServiceValidationError, match="powers"):
        await start(hass, lights={CIRCUIT: GREEN})
    assert not lights.calls and not runner(hass).house.holds


async def test_in_a_live_room_a_call_wins_and_the_light_rejoins_the_routine(hass, lights):
    await setup(hass, "live")
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    await start(hass)
    assert lights.of("turn_on")[-1]["rgb_color"] == [0, 255, 0]
    hass.states.async_set(CALL, "on")
    await hass.async_block_till_done()
    assert lights.of("turn_on")[-1]["rgb_color"] == [102, 0, 255]
    hass.states.async_set(CALL, "off")
    await hass.async_block_till_done()
    assert lights.of("turn_on")[-1]["rgb_color"] == [0, 255, 0]
    await end(hass)
    back = lights.of("turn_on")[-1]
    assert back["entity_id"] == IRIS and back["brightness_pct"] == 40 and "rgb_color" not in back


async def test_log_only_shows_holds_but_not_its_own_informs(hass, lights):
    await setup(hass, "log_only")
    hass.states.async_set(CALL, "on")
    await hass.async_block_till_done()
    assert not lights.calls
    await start(hass)
    assert lights.of("turn_on")[-1]["rgb_color"] == [0, 255, 0]


async def test_a_hold_survives_a_reload_without_flashing_again(hass, lights):
    entry = await setup(hass, "off")
    await start(hass, flash=True)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert runner(hass).room.held[IRIS].source == "alerts.washer"
    assert sum(1 for call in lights.of("turn_on") if call.get("flash")) == 1  # only when it started
    await end(hass)
    assert lights.of("turn_off")[-1]["entity_id"] == IRIS  # it was off before the hold


async def test_switching_the_room_to_off_keeps_a_hold(hass, lights):
    await setup(hass, "live")
    await start(hass)
    await hass.services.async_call("select", "select_option", {"entity_id": MODE, "option": "off"}, blocking=True)
    await hass.async_block_till_done()
    assert runner(hass).room.held[IRIS].source == "alerts.washer"
    await end(hass)
    assert lights.of("turn_off")[-1]["entity_id"] == IRIS


async def test_get_rooms_and_the_rooms_changed_event(hass, lights):
    events = async_capture_events(hass, EVENT_ROOMS_CHANGED)
    entry = await setup(hass, "live")
    assert len(events) == 1
    await start(hass)
    rooms = await hass.services.async_call(DOMAIN, "get_rooms", {}, blocking=True, return_response=True)
    office = rooms["rooms"]["office"]
    assert office["lights"] == [PLAY, IRIS, CIRCUIT] and office["can_hold"] == [PLAY, IRIS]
    assert office["mode"] == "live" and office["name"] == "Office"
    assert rooms["holds"]["alerts.washer"]["rooms"] == {"office": [IRIS]}
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(events) == 2
    rooms = await hass.services.async_call(DOMAIN, "get_rooms", {}, blocking=True, return_response=True)
    assert rooms == {"rooms": {}, "holds": {}}


def flashes(lights) -> int:
    return sum(1 for call in lights.of("turn_on") if call.get("flash"))


async def test_a_replace_flashes_only_when_its_lights_or_looks_change(hass, lights):
    await setup(hass, "off")
    await start(hass, flash=True, lights={PLAY: GREEN, IRIS: GREEN})
    assert flashes(lights) == 2
    await start(hass, flash=True, lights={PLAY: GREEN, IRIS: GREEN})  # nothing changed
    assert flashes(lights) == 2
    await start(hass, flash=True, name="Needs you", lights={PLAY: GREEN, IRIS: GREEN})  # only the name
    assert flashes(lights) == 2
    red = {"rgb_color": [255, 0, 0], "brightness_pct": 100}
    await start(hass, flash=True, lights={PLAY: red, IRIS: red})  # Running -> Needs you
    assert flashes(lights) == 4 and lights.of("turn_on")[-1]["flash"] == "short"
    await start(hass, lights={IRIS: red})  # shrinking, without flash
    assert flashes(lights) == 4
    assert lights.of("turn_off")[-1]["entity_id"] == PLAY  # back to how it was


async def test_a_hold_in_a_room_that_is_off_can_be_ended_from_the_page(hass, lights, hass_ws_client):
    """An off room is only a folded row on the page: its data still carries the hold,
    with the source the row's End button sends."""
    await setup(hass, "off")
    await start(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "room_routines/subscribe"})
    assert (await ws.receive_json())["success"]
    office = next(r for r in (await ws.receive_json())["event"]["rooms"] if r["id"] == "office")
    assert office["mode"] == "off"
    assert office["signals_now"] == [{"name": "Washing done", "source": "alerts.washer", "lights": [IRIS]}]
    await ws.send_json({"id": 2, "type": "room_routines/end_hold", "source": "alerts.washer"})
    reply = await ws.receive_json()
    while reply.get("id") != 2:  # the subscription may send an update first
        reply = await ws.receive_json()
    assert reply["result"] == {"ended": True}
    await hass.async_block_till_done()
    assert not runner(hass).room.held and lights.of("turn_off")[-1]["entity_id"] == IRIS
