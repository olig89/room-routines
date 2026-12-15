"""Holds from other integrations: lights held like an Inform, in any room mode."""

import pytest

from custom_components.room_routines.core.looks import LightTarget, Look
from custom_components.room_routines.core.periods import default_schedule
from custom_components.room_routines.core.room import ApplyLook, Room, RoomConfig
from custom_components.room_routines.core.rules import Condition
from custom_components.room_routines.core.serial import room_from
from custom_components.room_routines.core.signals import Signal, held_by

from .conftest import at

PLAY, IRIS = "light.play", "light.iris"
CALL = "binary_sensor.in_call"
WHITE = LightTarget(True, 36, 5000)
PURPLE = LightTarget(True, 100, None, (102, 0, 255))
GREEN = LightTarget(True, 100, None, (0, 255, 0))
RED = LightTarget(True, 100, None, (255, 0, 0))
CALL_SIGNAL = Signal("In a call", Condition(CALL), {IRIS: PURPLE})


def hold(source: str, look: LightTarget = GREEN, lights=(IRIS,), flash=False) -> Signal:
    return Signal(source.title(), None, {light: look for light in lights}, flash=flash, source=source)


def office(**over) -> RoomConfig:
    base = dict(name="Office", lights=(PLAY, IRIS), triggers=(), threshold_lux=None,
                looks={"Morning": Look({PLAY: WHITE, IRIS: WHITE})}, signals=(CALL_SIGNAL,))
    base.update(over)
    return RoomConfig(**base)


def make(config=None, live=True) -> Room:
    return Room(config or office(), default_schedule(), "Day", False, at(28, 10), live=live)


def looks_sent(decision):
    return [a for a in decision.actions if isinstance(a, ApplyLook)]


def test_a_signal_has_a_condition_or_a_source():
    with pytest.raises(ValueError):
        Signal("Neither", None, {IRIS: GREEN})
    with pytest.raises(ValueError):
        Signal("Both", Condition(CALL), {IRIS: GREEN}, source="alerts.washer")


def test_the_rooms_own_inform_wins_then_the_first_hold_started():
    washer, bins = hold("washer"), hold("bins", RED)
    assert held_by((CALL_SIGNAL,), {CALL: "on"}, (IRIS,), (washer, bins))[IRIS] is CALL_SIGNAL
    assert held_by((CALL_SIGNAL,), {CALL: "off"}, (IRIS,), (washer, bins))[IRIS] is washer
    # The room can put other integrations above its own Informs.
    assert held_by((CALL_SIGNAL,), {CALL: "on"}, (IRIS,), (washer,), externals_at=0)[IRIS] is washer


def test_a_hold_takes_the_light_flashes_and_the_routine_leaves_it_alone():
    room = make()
    room.start(at(28, 10), "timer")
    d = room.set_signals({}, {IRIS: WHITE}, at(28, 10, 5), external=(hold("washer", flash=True),))
    (sent,) = looks_sent(d)
    assert sent.signal and sent.flash and sent.look == Look({IRIS: GREEN})
    assert d.reason == "inform: Washer"
    d = room.period_changed("Evening", at(28, 17))
    assert all(IRIS not in a.look.lights for a in looks_sent(d))


def test_a_repeat_of_the_same_hold_does_nothing_and_a_new_look_is_applied():
    room = make()
    room.set_signals({}, {IRIS: WHITE}, at(28, 10), external=(hold("washer"),))
    assert not room.set_signals({}, {IRIS: GREEN}, at(28, 10, 1), external=(hold("washer"),)).actions
    d = room.set_signals({}, {IRIS: GREEN}, at(28, 10, 2), external=(hold("washer", RED),))
    assert looks_sent(d)[0].look == Look({IRIS: RED})
    assert room.before == {IRIS: WHITE}  # still how it was before the first


def test_in_a_live_room_the_light_rejoins_the_routine_when_the_hold_ends():
    room = make()
    room.start(at(28, 10), "timer")
    room.set_signals({}, {IRIS: WHITE}, at(28, 10, 5), external=(hold("washer"),))
    d = room.set_signals({}, {IRIS: GREEN}, at(28, 11))
    assert looks_sent(d)[0].look == Look({IRIS: WHITE}) and d.reason == "inform over: Washer"
    assert not room.held and not room.before


@pytest.mark.parametrize("on", [True, False])
def test_a_room_that_isnt_live_gives_the_light_back_to_how_it_was(on):
    room = make(live=False)
    room.start(at(28, 10), "timer")  # log only: the room believes it runs its lights
    before = LightTarget(True, 20, 2700) if on else LightTarget(False)
    d = room.set_signals({}, {IRIS: before}, at(28, 10, 5), external=(hold("washer"),))
    assert looks_sent(d)[0].look == Look({IRIS: GREEN})
    room.stop(at(28, 10, 30), "timer")  # the room's belief going off doesn't change "before"
    d = room.set_signals({}, {IRIS: GREEN}, at(28, 11))
    assert looks_sent(d)[0].look == Look({IRIS: before})


def test_a_room_that_isnt_live_doesnt_show_its_own_informs_but_shows_holds():
    room = make(live=False)
    assert not room.set_signals({CALL: "on"}, {IRIS: WHITE}, at(28, 10)).actions
    d = room.set_signals({CALL: "on"}, {IRIS: WHITE}, at(28, 10, 1), external=(hold("washer"),))
    assert room.held[IRIS].source == "washer" and looks_sent(d)[0].look == Look({IRIS: GREEN})


def test_a_call_takes_the_light_from_a_hold_and_gives_it_back_after():
    room = make()
    washer = (hold("washer"),)
    room.set_signals({CALL: "off"}, {IRIS: WHITE}, at(28, 10), external=washer)
    d = room.set_signals({CALL: "on"}, {IRIS: GREEN}, at(28, 10, 1), external=washer)
    assert looks_sent(d)[0].look == Look({IRIS: PURPLE})
    d = room.set_signals({CALL: "off"}, {IRIS: PURPLE}, at(28, 10, 2), external=washer)
    assert looks_sent(d)[0].look == Look({IRIS: GREEN})
    assert room.before == {IRIS: WHITE}


def test_switching_to_log_only_gives_back_own_informs_but_keeps_holds():
    room = make()
    room.set_signals({CALL: "on"}, {PLAY: WHITE, IRIS: WHITE}, at(28, 10),
                     external=(hold("washer", lights=(PLAY,)),))
    d = room.release_signals(at(28, 10, 5))
    (back,) = looks_sent(d)
    assert back.look == Look({IRIS: WHITE})
    assert set(room.held) == {PLAY} and room.before == {PLAY: WHITE}


def test_after_a_restart_a_hold_comes_back_without_a_flash_and_goes_back_to_before():
    room = make()
    room.before = {IRIS: LightTarget(True, 20, 2700)}  # remembered from before the restart
    d = room.set_signals({}, {IRIS: GREEN}, at(28, 10), flash=False, external=(hold("washer", flash=True),))
    assert not looks_sent(d)[0].flash
    d = room.set_signals({}, {IRIS: GREEN}, at(28, 11))
    assert looks_sent(d)[0].look == Look({IRIS: LightTarget(True, 20, 2700)})


def test_a_held_light_switched_off_by_hand_stays_off_after():
    room = make(live=False)
    room.set_signals({}, {IRIS: WHITE}, at(28, 10), external=(hold("washer"),))
    room.held_switched_off(IRIS)
    d = room.set_signals({}, {}, at(28, 11))
    assert looks_sent(d)[0].look == Look({IRIS: LightTarget(False)})


def test_signal_status_names_the_source():
    room = make()
    room.set_signals({}, {}, at(28, 10), external=(hold("washer", lights=(PLAY, IRIS)),))
    assert room.signal_status() == [{"name": "Washer", "source": "washer", "lights": [PLAY, IRIS]}]


def test_where_holds_rank_is_stored():
    config = room_from({"name": "Office", "lights": [PLAY], "triggers": [], "externals_at": 0})
    assert config.externals_at == 0
    assert room_from({"name": "Office", "lights": [PLAY], "triggers": []}).externals_at is None
