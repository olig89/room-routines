# Plan: holds from other integrations (0.18.0)

Status: **proposal, waiting for approval.** Nothing is built yet.

Another integration (an alert integration, say) can ask Room Routines to show something on a
room's lights, the way the room's own Informs do: the top layer, never overwritten by the
routine, motion or a blend, handed back when it ends. The light keeps a single writer: Room
Routines. The other integration only asks.

## The API

### `room_routines.inform_start`

```yaml
action: room_routines.inform_start
data:
  source: alerts.washer          # required: the caller's stable id; one hold per source
  name: Washing done             # optional: shown on the page, Timeline and logbook
  lights:                        # required: each light's look while held
    light.island_left:  {rgb_color: [0, 255, 0], brightness_pct: 100}
    light.island_right: {rgb_color: [0, 255, 0], brightness_pct: 100}
    light.desk:         {on: false}
  flash: true                    # optional: flash once when the hold starts (not on a repeat, not after a restart)
  effect: pulse                  # optional: one of the light's own effects
```

- A look per light uses the same keys as a stored Inform: `on` (default true),
  `brightness_pct`, `color_temp_kelvin`, `rgb_color`.
- Calling it again with the same `source` replaces that hold: new looks are applied, lights it no
  longer names go back. A repeat with nothing changed does nothing (no flash, no command), so a
  caller can safely re-send its state on every change or after its own restart.
- Flash rule (pinned 15 Dec for Glance Glow): with `flash: true` a hold flashes when it starts and
  when a replace changes its lights or looks (Running → Needs you). A replace with nothing
  changed never flashes, and a call without `flash` (shrinking to fewer lights, say) never does.
  A change of name or effect alone doesn't flash. Ending a hold, by `inform_end` or from the
  page, fires no event.
- The lights may be in several rooms: each room takes its own. A light listed in two rooms is
  held in both, so neither routine touches it; the look is sent once.
- **Refused, nothing applied**, with a clear error, if any light is in no Room Routines room ("…
  is in no Room Routines room: switch it directly"), or is a room's power circuit.
- Response data (optional): `{"rooms": {"<room_id>": ["light.…", …]}}`, which lights each room took.

### `room_routines.inform_end`

```yaml
action: room_routines.inform_end
data:
  source: alerts.washer
```

Every light the source held goes back. Ending a source that holds nothing is not an error.

### `room_routines.get_rooms` (public read, response only)

```yaml
action: room_routines.get_rooms
response_variable: rr
# rr = {"rooms": {"kitchen": {"name": "Kitchen", "area_id": "kitchen", "mode": "live",
#                             "lights": ["light.…"], "can_hold": ["light.…"]}},
#       "holds": {"alerts.washer": {"name": "Washing done", "lights": ["light.…"], "since": "…"}}}
```

`can_hold` is `lights` minus power circuits. Room Routines also fires the event
**`room_routines_rooms_changed`** whenever its rooms are set up or change (a reload, a saved
room), so a caller can cache the answer and refresh it on the event. This replaces reading Room
Routines' config entry options, which stay private.

## Behaviour

**Every room mode.** Holds from other integrations are applied in a room that is *live*, *log
only* or *off*: the caller decides whether its alert is real (it has its own log-only), and a
room that is off is often off because nothing else should run its lights (a door skirt in a room
with no routine).
- *Live*: exactly as an Inform: when it ends the light goes to what the room is doing now, else to
  how it was before the hold.
- *Log only* and *off*: the room isn't running its lights, so when the hold ends the light goes
  back to how it was before the hold took it (switched off by hand meanwhile: stays off).
- The room's **own** Informs keep today's rule: they hold lights only in a live room. In log only
  they are still written to the logbook as "would show", as now, but no longer block a hold from
  another integration (they aren't really showing). Switching a room from live to log only or
  off gives back its own Informs' lights; other integrations' holds stay.

**Priority.** On a light wanted by several holds: the room's own Informs first (so "In a call"
still wins), then other integrations' holds, the one that started first keeping the light (no
flicker when a second alert starts). A room can put other integrations above some of its own
Informs: the page shows one row, **"From other integrations"**, among the room's Informs, which can
be moved up or down like the others (on the room's settings and on the Timeline). Stored as the
room's `externals_at` (how many own Informs rank above it; unset = all of them).

**Restart and reload.** Each hold (source, name, looks, flash, effect, since) is kept in Room
Routines' own store (`room_routines.rooms`), with how each held light was before (already kept for
Informs, now in every mode). After a restart or reload the hold is applied again **without a
flash**, and the light still goes back to how it was before when it ends. A hold stays until its
`inform_end`; an admin can also end one from the page (the caller was removed, say).

**Hand changes.** As Informs today: a change to a held light shows until the hold changes;
switched off by hand, it stays off when the hold ends. Now in every mode, not only live.

**Shown.** In the room's `signals_now` on the page (with the source, e.g. "inform: Washing done
(alerts.washer) on Island Left, Island Right"), one logbook line per start and end (in any mode),
and on the Timeline: a lane per source that held lights in the room today, in its priority
position, filled from Room Routines' own record of start and end times (kept two days; the
recorder has no entity for it). Rooms that are off show such lanes too.

## How it's built

Reuses the Inform layer; no second mechanism.

- `core/signals.py`: `Signal` gains `source` (None for the room's own); `held_by` takes the
  active external holds and `externals_at` and returns the winner per light in the order above.
- `core/room.py`: `set_signals(..., external=(), own=True, live=True)`: `own=False` leaves the
  room's own Informs out (a room that isn't live); `live=False` makes `_fallback` go back to
  "before" only. `release_signals` gains `own_only`. `RoomConfig.externals_at`.
- `house.py`: the house keeps the holds (by source) and their store; each runner gets its rooms'
  share and runs `set_signals` with them. `_run` carries out a hold's commands in every mode (other
  commands stay live-only); `_on_light` watches held lights in every mode; `_persist` keeps
  "before" in every mode. Logbook lines.
- `__init__.py`, `services.yaml`, `strings.json`: the three actions; the event.
- `websocket.py` / `timeline.py` / page: `signals_now` with source, holds list, end button,
  the "From other integrations" row and lane, reorder with the marker.
- README: a short "For other integrations" section (the three actions, the event, the rules
  above), generic examples only.

**Tests.** Pure-Python core: priority (own above, marker moves it, first-started among externals),
replace and end, off-room and log-only fallback to "before", hand switch-off kept, no flash after
restart, own Informs ignored when not live. Integration: the three actions, refusal of a light in
no room and of a power circuit (nothing applied), a hold in an off room switching the real light,
surviving a reload, `get_rooms` and the event.

## Order of work

1. This plan (docs only).
2. PR **holds core + actions** (core, house, actions, store, logbook, tests).
3. PR **holds on the page** (signals_now, marker row, Timeline lanes, end button, README).
4. PR **0.18.0** (version in `manifest.json`, `const.py`, the panel) and the release, with
   Oli's OK. Not installed on any house without him.

Each PR merges after CI passes.

## Out of scope

- An Inform that follows another integration's alert by entity (not needed once holds exist).
- Holds on lights in no room: the caller switches those itself.
- Expiry times on holds: the caller ends its own; the page's end button covers a caller that
  is gone.
