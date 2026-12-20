"""Time-based routines end to end: a room without sensors, started by an action,
following the day with blending and its own evening, paused by a hand change,
and timers."""

from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.components.light import LightEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.room_routines.const import DOMAIN
from custom_components.room_routines.core.periods import default_schedule
from custom_components.room_routines.core.serial import schedule_to

PLAY = "light.office_play"
STATUS = "sensor.office_routine_status"
WORKDAY = "binary_sensor.workday_sensor"
MONDAY_10 = "2026-09-28 07:00:00+00:00"  # 10:00 in Helsinki

FOCUS = {"lights": {PLAY: {"on": True, "brightness_pct": 40, "color_temp_kelvin": 5000}}}
DARK = {"lights": {PLAY: {"on": True, "brightness_pct": 5, "color_temp_kelvin": 2200}}}


@pytest.fixture(autouse=True)
async def morning(hass: HomeAssistant, helsinki, freezer):
    freezer.move_to(MONDAY_10)


def office(**over):
    room = {
        "name": "Office", "area_id": None, "lights": [PLAY], "triggers": [], "holds": [],
        "threshold_lux": None, "timeout_s": 300, "cooldown_s": 30, "drift_s": 90, "fade_out_s": 15,
        "looks": {"Morning": FOCUS, "Evening": DARK},
        "blends": {"Day": 300},
        "period_starts": {"Evening": "18:00"},
    }
    room.update(over)
    return {**schedule_to(default_schedule()), "rooms": {"office": room}}


async def setup(hass: HomeAssistant, **over) -> MockConfigEntry:
    # A light that fades itself (a Hue bulb), so blending is one command per step.
    hass.states.async_set(PLAY, "off", {"supported_features": LightEntityFeature.TRANSITION})
    entry = MockConfigEntry(domain=DOMAIN, title="Room Routines", data={}, options=office(**over))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call(
        "select", "select_option", {"entity_id": "select.office_routine_mode", "option": "live"}, blocking=True
    )
    return entry


async def at(hass: HomeAssistant, freezer, when: str) -> None:
    freezer.move_to(when)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def room(hass: HomeAssistant):
    return hass.config_entries.async_entries(DOMAIN)[0].runtime_data.rooms["office"].room


async def test_the_action_starts_the_routine_and_the_room_follows_the_day(hass, lights, freezer):
    await setup(hass)
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    assert lights.of("turn_on")[-1] == {
        "entity_id": PLAY, "brightness_pct": 40, "color_temp_kelvin": 5000,
    }
    # 16:45 is a quarter of the way through the five hours centred on 18:00 (15:30-20:30).
    await at(hass, freezer, "2026-09-28 13:45:00+00:00")
    last = lights.of("turn_on")[-1]
    assert last["brightness_pct"] == pytest.approx(31.2, abs=0.1)
    assert last["transition"] == 120
    assert 3700 < last["color_temp_kelvin"] < 3900
    # 17:30: the house is in its Evening, the office isn't yet.
    await at(hass, freezer, "2026-09-28 14:30:00+00:00")
    assert room(hass).period == "Day"
    # 18:00: the office's own Evening, half way through the blend.
    await at(hass, freezer, "2026-09-28 15:00:01+00:00")
    assert room(hass).period == "Evening"
    last = lights.of("turn_on")[-1]
    assert last["brightness_pct"] == pytest.approx(22.5, abs=0.1) and last["transition"] == 90
    assert "Evening" in hass.states.get(STATUS).attributes["reason"]
    # The blend carries on, and ends on the Evening look at 20:30.
    await at(hass, freezer, "2026-09-28 16:00:00+00:00")
    await at(hass, freezer, "2026-09-28 17:31:00+00:00")
    assert lights.of("turn_on")[-1] == {
        "entity_id": PLAY, "brightness_pct": 5, "color_temp_kelvin": 2200, "transition": 120,
    }


async def test_a_hand_change_pauses_the_routine_until_the_lights_go_off(hass, lights, freezer):
    await setup(hass, hand_hold="until_off")
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:20+00:00")  # past the matcher's settle window
    hass.states.async_set(PLAY, "on", {"brightness": 255})  # someone turns it up
    await hass.async_block_till_done()
    assert room(hass).paused
    sent = len(lights.calls)
    await at(hass, freezer, "2026-09-28 12:30:00+00:00")
    assert len(lights.calls) == sent  # no blending while paused
    hass.states.async_set(PLAY, "off")
    await hass.async_block_till_done()
    assert not room(hass).paused and room(hass).state.value == "idle"


async def test_lights_switched_on_by_hand_join_the_routine_when_asked(hass, lights, freezer):
    await setup(hass, on_by_hand="routine")
    hass.states.async_set(PLAY, "on", {"brightness": 255})
    await hass.async_block_till_done()
    assert not lights.of("turn_on")
    await at(hass, freezer, "2026-09-28 07:00:04+00:00")
    assert lights.of("turn_on")[-1]["brightness_pct"] == 40


async def test_a_workday_timer_switches_on_only_on_workdays(hass, lights, freezer):
    hass.states.async_set(WORKDAY, "on")
    await setup(hass, timers=[{"at": "10:30", "action": "on", "days": "workdays"},
                              {"at": "11:00", "action": "off"}])
    await at(hass, freezer, "2026-09-28 07:30:01+00:00")  # 10:30
    assert lights.of("turn_on")[-1]["brightness_pct"] == 40
    await at(hass, freezer, "2026-09-28 08:00:01+00:00")  # 11:00
    assert lights.of("turn_off")[-1]["entity_id"] == PLAY
    hass.states.async_set(WORKDAY, "off")  # Tuesday is a public holiday, say
    on_before = len(lights.of("turn_on"))
    await at(hass, freezer, "2026-09-29 07:30:01+00:00")
    assert len(lights.of("turn_on")) == on_before


async def test_a_dark_only_timer_waits_for_the_dark(hass, lights, freezer):
    await setup(hass, timers=[{"at": "10:30", "action": "on", "only_dark": True},
                              {"at": "21:00", "action": "on", "only_dark": True}])
    await at(hass, freezer, "2026-09-28 07:30:01+00:00")  # 10:30: sun up, Dark Days off
    assert not lights.of("turn_on")
    await at(hass, freezer, "2026-09-28 18:00:01+00:00")  # 21:00: dark
    assert lights.of("turn_on")[-1]["brightness_pct"] == 5


PC = "binary_sensor.office_pc"
BEDTIME = "binary_sensor.quiet_hours"


async def test_a_starter_starts_the_routine_when_it_turns_on(hass, lights, freezer):
    hass.states.async_set(PC, "off")
    await setup(hass, starters=[{"entity": PC, "state": "on"}])
    hass.states.async_set(PC, "on")
    await hass.async_block_till_done()
    assert lights.of("turn_on")[-1]["brightness_pct"] == 40
    assert "is on" in hass.states.get(STATUS).attributes["reason"]
    # Staying on, or going off, does nothing more.
    sent = len(lights.calls)
    hass.states.async_set(PC, "on", {"x": 1})
    hass.states.async_set(PC, "off")
    await hass.async_block_till_done()
    assert len(lights.calls) == sent


async def test_only_when_holds_back_a_timer(hass, lights, freezer):
    hass.states.async_set(BEDTIME, "on")
    await setup(hass, timers=[{"at": "10:30", "action": "on"}],
                only_when=[{"entity": BEDTIME, "state": "on", "negate": True}])
    await at(hass, freezer, "2026-09-28 07:30:01+00:00")
    assert not lights.of("turn_on")
    assert "only when" in hass.states.get(STATUS).attributes["reason"]


async def test_a_house_rule_dims_a_lit_room_and_lets_go_after(hass, lights, freezer):
    hass.states.async_set(BEDTIME, "off")
    options = office()
    options["house_rules"] = [{"when": {"entity": BEDTIME, "state": "on"}, "action": "cap", "max_pct": 10}]
    hass.states.async_set(PLAY, "off", {"supported_features": LightEntityFeature.TRANSITION})
    entry = MockConfigEntry(domain=DOMAIN, title="Room Routines", data={}, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call(
        "select", "select_option", {"entity_id": "select.office_routine_mode", "option": "live"}, blocking=True
    )
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    assert lights.of("turn_on")[-1]["brightness_pct"] == 40
    hass.states.async_set(BEDTIME, "on")
    await hass.async_block_till_done()
    assert lights.of("turn_on")[-1]["brightness_pct"] == 10
    assert "no brighter than 10 %" in hass.states.get(STATUS).attributes["reason"]
    hass.states.async_set(BEDTIME, "off")
    await hass.async_block_till_done()
    assert lights.of("turn_on")[-1]["brightness_pct"] == 40


async def live(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        "select", "select_option", {"entity_id": "select.office_routine_mode", "option": "live"}, blocking=True
    )
    await hass.async_block_till_done()


async def test_a_running_routine_carries_on_after_a_restart(hass, lights, freezer):
    entry = await setup(hass)
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    hass.states.async_set(PLAY, "on", {"brightness": 102, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    assert room(hass).state.value == "owned"
    assert hass.states.get(STATUS).attributes["layer"] == "ambient"
    await at(hass, freezer, "2026-09-28 07:00:10+00:00")  # the memory is written
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await live(hass)
    r = room(hass)
    assert r.state.value == "owned", r.last.reason
    assert r.last.reason.startswith("picked up again after a restart")
    assert hass.states.get(STATUS).attributes["layer"] == "ambient"
    # It follows the day again: at 16:45 it's blending.
    await at(hass, freezer, "2026-09-28 13:45:00+00:00")
    assert lights.of("turn_on")[-1]["brightness_pct"] == pytest.approx(31.2, abs=0.1)


async def test_lights_on_by_hand_before_a_restart_stay_left_alone(hass, lights, freezer):
    entry = await setup(hass)
    hass.states.async_set(PLAY, "on", {"brightness": 255})  # nothing to do with the routine
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:10+00:00")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await live(hass)
    assert room(hass).state.value == "manual"
    assert hass.states.get(STATUS).attributes["layer"] == "hand"


async def test_a_light_reporting_late_after_a_restart_is_still_picked_up(hass, lights, freezer):
    entry = await setup(hass)
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    hass.states.async_set(PLAY, "on", {"brightness": 102, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:10+00:00")
    hass.states.async_set(PLAY, "unavailable")  # the restart: the light isn't back yet
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await live(hass)
    assert room(hass).state.value == "idle"
    await at(hass, freezer, "2026-09-28 07:01:00+00:00")
    hass.states.async_set(PLAY, "on", {"brightness": 102, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    assert room(hass).state.value == "owned", room(hass).last.reason


async def test_a_knx_light_reporting_off_then_on_after_a_restart_is_picked_up(hass, lights, freezer):
    entry = await setup(hass)
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    hass.states.async_set(PLAY, "on", {"brightness": 102, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:10+00:00")
    hass.states.async_set(PLAY, "unavailable")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await live(hass)
    hass.states.async_set(PLAY, "off")  # the entity loads before its bus read answers
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:40+00:00")
    hass.states.async_set(PLAY, "on", {"brightness": 102, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    assert room(hass).state.value == "owned", room(hass).last.reason


async def test_a_restart_sends_the_look_once(hass, lights, freezer):
    entry = await setup(hass)
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    hass.states.async_set(PLAY, "on", {"brightness": 102, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:10+00:00")
    sent = len(lights.of("turn_on"))
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await live(hass)
    assert room(hass).state.value == "owned"
    assert len(lights.of("turn_on")) - sent <= 1


async def picked_up_after_a_restart(hass, freezer, entry) -> None:
    """Run the routine, restart Home Assistant and pick the routine up again."""
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    hass.states.async_set(PLAY, "on", {"brightness": 102, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:10+00:00")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await live(hass)
    assert room(hass).state.value == "owned"


async def test_a_light_settling_after_a_restart_is_not_a_hand_change(hass, lights, freezer):
    # A template light over a slow (mesh) lamp reports in seconds after the room
    # was picked up, at a level the room never asked for: it is waking up, not a
    # person. The room keeps it and sends it its look again.
    entry = await setup(hass)
    await picked_up_after_a_restart(hass, freezer, entry)
    sent = len(lights.of("turn_on"))
    await at(hass, freezer, "2026-09-28 07:00:20+00:00")
    hass.states.async_set(PLAY, "on", {"brightness": 230, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    r = room(hass)
    assert not r.hand, r.last.reason
    await at(hass, freezer, "2026-09-28 07:00:30+00:00")
    again = lights.of("turn_on")[sent:]
    assert again and again[-1]["brightness_pct"] == 40, again


async def test_a_light_back_late_after_a_restart_gets_its_own_time_to_settle(hass, lights, freezer):
    lamp = "light.office_lamp"
    hass.states.async_set(lamp, "off", {"supported_features": LightEntityFeature.TRANSITION})
    both = {"lights": {**FOCUS["lights"], lamp: FOCUS["lights"][PLAY]}}
    entry = await setup(hass, lights=[PLAY, lamp], looks={"Morning": both, "Evening": DARK})
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    on = {"brightness": 102, "supported_features": LightEntityFeature.TRANSITION}
    hass.states.async_set(PLAY, "on", on)
    hass.states.async_set(lamp, "on", on)
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:10+00:00")
    hass.states.async_set(lamp, "unavailable")  # the restart: this one isn't back yet
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await live(hass)
    assert room(hass).state.value == "owned"
    await at(hass, freezer, "2026-09-28 07:03:00+00:00")  # past PLAY's two minutes
    hass.states.async_set(lamp, "on", {"brightness": 230, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    assert lamp not in room(hass).hand, room(hass).last.reason


async def test_a_change_well_after_a_restart_is_still_by_hand(hass, lights, freezer):
    entry = await setup(hass)
    await picked_up_after_a_restart(hass, freezer, entry)
    await at(hass, freezer, "2026-09-28 07:05:00+00:00")
    hass.states.async_set(PLAY, "on", {"brightness": 230, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    assert PLAY in room(hass).hand


async def test_a_person_in_home_assistant_just_after_a_restart_is_by_hand(hass, lights, freezer, hass_admin_user):
    from homeassistant.core import Context

    entry = await setup(hass)
    await picked_up_after_a_restart(hass, freezer, entry)
    await at(hass, freezer, "2026-09-28 07:00:20+00:00")
    hass.states.async_set(
        PLAY, "on", {"brightness": 230, "supported_features": LightEntityFeature.TRANSITION},
        context=Context(user_id=hass_admin_user.id),
    )
    await hass.async_block_till_done()
    assert PLAY in room(hass).hand


MOTION = "binary_sensor.office_motion"
BRIGHT = {"lights": {PLAY: {"on": True, "brightness_pct": 80, "color_temp_kelvin": 4000}}}


async def test_someone_there_brightens_the_routine_and_hands_back(hass, lights, freezer):
    hass.states.async_set(MOTION, "off")
    await setup(
        hass, triggers=[MOTION], timeout_s=30, fade_out_s=15, someone_looks={"Day": BRIGHT},
        timers=[{"at": "06:00", "action": "on", "days": "every_day"}],
    )
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    assert lights.of("turn_on")[-1]["brightness_pct"] == 40  # the routine's Focus look
    hass.states.async_set(MOTION, "on")
    await hass.async_block_till_done()
    assert lights.of("turn_on")[-1]["brightness_pct"] == 80
    assert hass.states.get(STATUS).attributes["layer"] == "someone"
    hass.states.async_set(MOTION, "off")
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:40+00:00")
    back = lights.of("turn_on")[-1]
    assert back["brightness_pct"] == 40 and not lights.of("turn_off")
    assert hass.states.get(STATUS).attributes["layer"] == "ambient"


async def test_save_look_writes_the_someone_table(hass, lights, hass_ws_client):
    entry = await setup(hass, triggers=[MOTION])
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({
        "type": "room_routines/save_look", "room_id": "office", "period": "Day", "layer": "someone",
        "how": "custom", "look": BRIGHT,
    })
    msg = await client.receive_json()
    assert msg["success"], msg
    stored = hass.config_entries.async_get_entry(entry.entry_id).options["rooms"]["office"]
    assert stored["someone_looks"]["Day"]["lights"][PLAY]["brightness_pct"] == 80
    assert "Day" not in stored["looks"]


IRIS = "light.office_iris"
CALL = "binary_sensor.in_a_call"
PURPLE = {"on": True, "brightness_pct": 100, "rgb": [102, 0, 255]}


async def test_a_call_signal_takes_the_iris_and_gives_it_back(hass, lights, freezer):
    hass.states.async_set(IRIS, "off", {"supported_features": LightEntityFeature.TRANSITION})
    hass.states.async_set(CALL, "off")
    signal = {"name": "In a call", "when": {"entity": CALL, "state": "on"}, "lights": {IRIS: PURPLE}}
    focus = {"lights": {PLAY: FOCUS["lights"][PLAY], IRIS: FOCUS["lights"][PLAY]}}
    await setup(hass, lights=[PLAY, IRIS], looks={"Morning": focus, "Evening": DARK}, signals=[signal])
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    hass.states.async_set(IRIS, "on", {"brightness": 102, "supported_features": LightEntityFeature.TRANSITION})
    hass.states.async_set(CALL, "on")
    await hass.async_block_till_done()
    call = lights.of("turn_on")[-1]
    assert call["entity_id"] == IRIS and call["rgb_color"] == [102, 0, 255]
    # Someone changes the Iris during the call: the room isn't paused by it.
    await at(hass, freezer, "2026-09-28 07:00:30+00:00")
    hass.states.async_set(IRIS, "on", {"brightness": 30, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    assert not room(hass).paused
    attrs = hass.states.get(STATUS).attributes
    hass.states.async_set(CALL, "off")
    await hass.async_block_till_done()
    back = lights.of("turn_on")[-1]
    assert back["entity_id"] == IRIS and back["brightness_pct"] == 40 and "rgb_color" not in back


async def test_a_signal_gives_a_scene_look_its_hs_colour_back(hass, lights):
    """The scene editor saves a colour as hs_color only: the light goes back to
    that colour, not just its brightness, when the signal ends."""
    assert await async_setup_component(hass, "scene", {"scene": [{
        "id": "office_warm", "name": "Office Warm",
        "entities": {IRIS: {"state": "on", "brightness": 102, "hs_color": [30, 100]}},
    }]})
    hass.states.async_set(IRIS, "off", {"supported_features": LightEntityFeature.TRANSITION})
    hass.states.async_set(CALL, "off")
    signal = {"name": "In a call", "when": {"entity": CALL, "state": "on"}, "lights": {IRIS: PURPLE}}
    await setup(hass, lights=[IRIS], looks={"Morning": {"scene": "scene.office_warm"}, "Evening": DARK},
                signals=[signal])
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    hass.states.async_set(IRIS, "on", {"brightness": 102, "color_mode": "hs", "rgb_color": [255, 128, 0],
                                       "supported_features": LightEntityFeature.TRANSITION})
    hass.states.async_set(CALL, "on")
    await hass.async_block_till_done()
    assert lights.of("turn_on")[-1]["rgb_color"] == [102, 0, 255]
    hass.states.async_set(IRIS, "on", {"brightness": 255, "color_mode": "hs", "rgb_color": [102, 0, 255],
                                       "supported_features": LightEntityFeature.TRANSITION})
    hass.states.async_set(CALL, "off")
    await hass.async_block_till_done()
    back = lights.of("turn_on")[-1]
    assert back["entity_id"] == IRIS and back["rgb_color"] == [255, 128, 0]
    assert back["brightness_pct"] == pytest.approx(40, abs=0.1)


LAMP = "light.office_lamp"


async def test_a_light_changed_by_hand_for_minutes_goes_back_on_time(hass, lights, freezer):
    """Only the touched light is held, and the room wakes for its time even while
    it also waits for something else."""
    hass.states.async_set(LAMP, "off", {"supported_features": LightEntityFeature.TRANSITION})
    both = {"lights": {PLAY: FOCUS["lights"][PLAY], LAMP: {"on": True, "brightness_pct": 30}}}
    await setup(hass, lights=[PLAY, LAMP], looks={"Morning": both, "Evening": DARK},
                hand_hold="minutes", hand_minutes=20, blends={})
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:20+00:00")
    hass.states.async_set(LAMP, "on", {"brightness": 255})  # someone turns the lamp up
    await hass.async_block_till_done()
    assert set(room(hass).hand) == {LAMP} and not room(hass).paused
    assert "changed by hand" in hass.states.get(STATUS).attributes["reason"]
    sent = len(lights.calls)
    await at(hass, freezer, "2026-09-28 07:10:00+00:00")
    assert len(lights.calls) == sent
    await at(hass, freezer, "2026-09-28 07:20:21+00:00")
    assert room(hass).hand == {}
    assert lights.of("turn_on")[-1]["entity_id"] == LAMP
    assert lights.of("turn_on")[-1]["brightness_pct"] == 30


async def test_a_stepped_drift_leaves_a_light_changed_by_hand_and_carries_on_with_the_rest(hass, lights, freezer):
    """Lights that can't fade themselves drift in steps: a hand change stops the
    steps for that light only, and another light's rejoin doesn't freeze them."""
    await setup(hass, lights=[PLAY, LAMP], blends={}, hand_hold="minutes", hand_minutes=1,
                looks={"Morning": {"lights": {PLAY: {"on": True, "brightness_pct": 80}, LAMP: {"on": True, "brightness_pct": 80}}},
                       "Evening": {"lights": {PLAY: {"on": True, "brightness_pct": 10}, LAMP: {"on": True, "brightness_pct": 10}}}})
    hass.states.async_set(PLAY, "off")  # no transition support: stepped fades
    hass.states.async_set(LAMP, "off")
    await hass.async_block_till_done()
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    # 18:00 the office's Evening: a 90 s stepped drift for both.
    await at(hass, freezer, "2026-09-28 15:00:01+00:00")
    await at(hass, freezer, "2026-09-28 15:00:20+00:00")
    hass.states.async_set(LAMP, "on", {"brightness": 255})  # someone turns the lamp up mid-drift
    await hass.async_block_till_done()
    assert LAMP in room(hass).hand
    before = len([c for c in lights.of("turn_on") if c["entity_id"] == LAMP])
    await at(hass, freezer, "2026-09-28 15:00:50+00:00")
    assert len([c for c in lights.of("turn_on") if c["entity_id"] == LAMP]) == before  # no more steps for it
    play_steps = len([c for c in lights.of("turn_on") if c["entity_id"] == PLAY])
    await at(hass, freezer, "2026-09-28 15:01:35+00:00")
    assert len([c for c in lights.of("turn_on") if c["entity_id"] == PLAY]) > play_steps  # still drifting


async def test_a_light_set_by_hand_blends_into_the_next_period_from_how_it_was_set(hass, lights, freezer):
    await setup(hass, hand_hold="blends")
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:20+00:00")
    hass.states.async_set(PLAY, "on", {  # someone picks a dinner scene
        "brightness": 204, "color_mode": "color_temp", "color_temp_kelvin": 3000,
        "supported_features": LightEntityFeature.TRANSITION,
    })
    await hass.async_block_till_done()
    assert "blending into it" in hass.states.get(STATUS).attributes["reason"]
    # 16:45 is halfway from 15:30 to the changeover at 18:00: halfway from 80 % to where the
    # room's look is at the changeover (22.5 %).
    await at(hass, freezer, "2026-09-28 13:45:00+00:00")
    last = lights.of("turn_on")[-1]
    assert last["brightness_pct"] == pytest.approx(51.25, abs=0.1) and last["transition"] == 120
    assert 3000 <= last["color_temp_kelvin"] < 3060
    await at(hass, freezer, "2026-09-28 15:00:01+00:00")
    assert room(hass).hand == {}  # the office's Evening takes it back


async def test_a_hand_change_is_left_for_20_minutes_by_default(hass, lights, freezer):
    await setup(hass)
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:00:20+00:00")
    hass.states.async_set(PLAY, "on", {"brightness": 255})  # someone turns it up
    await hass.async_block_till_done()
    assert PLAY in room(hass).hand
    await at(hass, freezer, "2026-09-28 07:21:00+00:00")
    assert PLAY not in room(hass).hand  # back with the routine after 20 minutes


async def test_reports_during_a_blend_transition_are_not_hand_changes(hass, lights, freezer):
    """The bug in Oli's office: a blend step goes out with a 120 s transition and
    the lamp reports levels on the way, long after the 10 s settle window."""
    await setup(hass, hand_hold="until_off")
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    hass.states.async_set(PLAY, "on", {"brightness": 102, "supported_features": LightEntityFeature.TRANSITION})
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 13:45:00+00:00")  # a blend step: 40 % -> 31.2 % over 120 s
    assert lights.of("turn_on")[-1]["transition"] == 120
    for second, level in ((30, 95), (60, 88), (100, 82)):  # 37 %, 34.5 %, 32 %
        await at(hass, freezer, f"2026-09-28 13:45:{second % 60:02d}+00:00" if second < 60
                 else f"2026-09-28 13:46:{second - 60:02d}+00:00")
        hass.states.async_set(PLAY, "on", {"brightness": level, "supported_features": LightEntityFeature.TRANSITION})
        await hass.async_block_till_done()
        assert not room(hass).paused and PLAY not in room(hass).hand


async def test_a_colour_settling_at_the_same_level_is_not_a_hand_change(hass, lights, freezer):
    await setup(hass, hand_hold="until_off")
    await hass.services.async_call(DOMAIN, "switch_on", {"entity_id": STATUS}, blocking=True)
    await hass.async_block_till_done()
    hass.states.async_set(PLAY, "on", {"brightness": 102, "color_temp_kelvin": 5000})
    await hass.async_block_till_done()
    await at(hass, freezer, "2026-09-28 07:05:00+00:00")  # minutes later, no command since
    hass.states.async_set(PLAY, "on", {"brightness": 102, "color_temp_kelvin": 4878, "hs_color": [26.9, 20.9]})
    await hass.async_block_till_done()
    assert not room(hass).paused and PLAY not in room(hass).hand
