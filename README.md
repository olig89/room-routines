<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/olig89/room-routines/main/custom_components/room_routines/brand/dark_logo.png">
    <img alt="Room Routines" src="https://raw.githubusercontent.com/olig89/room-routines/main/custom_components/room_routines/brand/logo.png" height="72">
  </picture>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=olig89&repository=room-routines&category=integration"><img alt="Home Assistant Marketplace, custom repository" src="https://img.shields.io/badge/HA%20Marketplace-custom-41BDF5"></a>
  <a href="https://github.com/olig89/room-routines/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/olig89/room-routines?color=C9701C"></a>
  <img alt="Home Assistant 2026.9 or later" src="https://img.shields.io/badge/Home%20Assistant-2026.9%2B-18BCF2">
  <a href="https://github.com/olig89/room-routines/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/olig89/room-routines/actions/workflows/tests.yml/badge.svg"></a>
</p>

Lights that follow your household's daily routine, for Home Assistant: by
motion, by the clock, or both.

Each room switches to the look chosen for the current period of the day
(overnight, early morning, morning, day, evening) when someone arrives, if the
room is dark enough, and switches off when they leave. A room without sensors
(an office, a living room) can run a time-based routine instead: started by a
timer, a button or the lights being switched on, it follows the day, blending
gradually from one period's look to the next, and a room can have its own
period times (an office's evening starting after the working day). On Dark Days (grey days,
judged from the weather and/or a light sensor) rooms can use a second set of
looks, or their usual looks dimmer or brighter. A look can
be a Home Assistant scene. A light switched on by hand is left alone, and changes
made by hand are remembered so the page can suggest better looks or times. Each
room can run in log-only mode first.

**Status: early development.** Install from the Home Assistant Marketplace as a custom repository: [open it in your Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=olig89&repository=room-routines&category=integration) (HACS before Home Assistant 2026.11).

## What you get

- **A sidebar page** (admins only for now):
  - **Status**: each room's mode, what it's doing and why, the switch-off countdown, its light level against the threshold, its sensors (lit when they see someone), its lights and the look for the current period.
  - **Room detail**: a looks table (period × light) for Normal days and for Dark Days, with icon buttons under each period name: *Save as now* (saves the lights as a Home Assistant scene through the scene editor's own API, so the same scene can go on a wall button), *Pick a scene*, *Edit*, *Keep dark* and *Use previous* / *Use Normal*; suggestions from how the lights get changed by hand; what the room did, from Home Assistant's history; and for rooms in log-only, a **dry-run check** that pairs every switch the room would have made with the light's real switch and scores the match.
  - **Timeline**: every room's day from midnight to midnight, coloured like the light itself (brightness and colour temperature or colour, from the looks and scenes), worked out from the same settings the rooms run on. Today at the top: the periods with a now line, sunrise and sunset, when a Dark Day can happen and why today is or isn't one, and Lights out. Rooms come in two groups, *On when someone's there* (striped: dark until someone comes in) and *All-day routines* (solid, from their timers to Lights out, with blends as gradients). A room gets a lane per way its day can go: days that run the same share one ("Every day", "Mon–Fri"), a Dark Day lane appears only where it differs, each "while …" rule gets the whole day as it goes while the rule holds, each Inform gets a lane in its colour, and so does each hold from another integration today (see "For other integrations"). Rules and Informs are in priority order (the first that holds wins); administrators drag a lane, or use its arrows, to change the order. Left of the now line is today so far, from Home Assistant's history: when the lights were really on (grey where they were switched on another way; history doesn't keep colours), changes by hand, and when each rule and Inform held. Tap a band to see its look, light by light. Rooms in the same area sit together, and rooms that aren't set up fold into one line.
  - **Settings** (administrators only, and refused to anyone else by the server): Lights out; add, change or remove rooms, with lights and sensors suggested from the area and any entity choosable; change, add, rename or remove periods (rooms' looks follow a renamed period, and a removed period's look passes to the period after it when that one was using it); Dark Days (where the reading comes from, which periods, the thresholds, the sunlight floor and the brightness). Periods and Dark Days can also be set from the integration's *Configure* screen in Home Assistant.
  - A header with the current period, a stealth switch, and a banner across the page while stealth is on.
- **Setup** creates five periods (overnight 23:00, early morning 05:30, morning
  07:00, day 09:00, evening 17:00). In the settings you can change the times,
  give some days different times, and add, rename or remove periods (one or
  more).
- **Every area with lights becomes a room**, switched off so it does nothing
  until you set it up; hide the ones you'll never use (they stay hidden until
  you show them again). More rooms can be added in the settings.
- **Rooms** are set up in the settings. Pick an area and its lights and
  motion/presence sensors are suggested; every field takes any entity. Each
  sensor is either one that can switch the lights on or one that can only keep
  them on (any kind of sensor can take either role). Plus a light-level sensor,
  the lux threshold, the timeout, the fade-out (15 s by default), the cooldown
  after a hand switch-off, and the drift time when the period changes. Lights
  switched off by hand while a sensor still sees someone (lying in the bath)
  stay off until the room has been empty for its timeout, not just the cooldown.
  Sensors are optional.
- **Time-based routines** (per room, all optional):
  - **its own period times**: move a period for this room only;
  - **blending**: brightness and colour move gradually from one period's look to
    the next over a window centred on the changeover, half before and half after
    (looks that set a level and colour temperature or colour). Every period blends
    over 30 minutes (15 either side) unless the room sets its own minutes; 0
    switches it off. A light that can't blend (off, or at its last brightness)
    changes at the changeover;
  - **lights switched on another way** (a wall switch, an app): leave them alone
    (default) or start the routine;
  - **timers**: start the routine or switch off at a time, every day, on workdays
    (from Home Assistant's Workday integration if you have one, else Monday to
    Friday) or on chosen days, optionally only when it's dark and only if chosen
    people are home;
  - the **Start a room's routine** / **Switch a room off** actions
    (`room_routines.switch_on` / `switch_off`, given the room's Status sensor),
    for wall buttons.
  A light changed by hand while the room runs it is left as it was set; the
  room's other lights carry on. Per room, it's left alone for a number of
  minutes (the default: 20), until the lights are switched off, or until the
  routine moves on (a new period, a Dark Day change, a rule starting or ending,
  someone arriving or the room emptying), and then goes back to what the room
  is doing. A room that blends can instead leave it as set until the next
  period, blending into it: over the first half of the room's blend the light
  moves from how it was set (a scene picked for dinner) to where the room's look
  is at the changeover, and the next period takes it back when it starts. A light set to a colour where the
  next look has a white (or the other way round), or one that was off, waits
  for the next period instead. It's also let go when the routine moves on in
  another way, as above. The room's own changes aren't mistaken for a person's: a light
  reporting its progress during a transition, reporting late, or only settling
  its colour at the same level counts as the room's doing.
  A sensor can be marked **off at once**: when it goes off (a pantry door
  closing) the lights go off straight away, without waiting for the other
  sensors, the timeout or the fade. It ignores the hold sensors, so don't use
  it where someone could be left inside (a toddler in a pantry). A room without sensors stays on until something switches it off.
  A routine that was running carries on after Home Assistant restarts (a hand
  change that was holding it stays held), instead of the room treating its lit
  lights as switched on by hand. A light that reports in late after the restart
  still counts, for up to five minutes. For two minutes after the routine is
  picked up (from its first report, for a light that's back later), a light
  showing a level the room didn't ask for is taken as still waking up (a
  template light over a slow lamp, a status read answering late), not as a
  change by hand: the room sends it its look again. A change made in Home
  Assistant itself in those minutes still counts as by hand.
- **Listening to the rest of the house** (per room, all optional):
  - **starters**: start the routine when any entity reaches a state (a computer
    switching on, a door opening, someone coming home); unlike a motion sensor it
    doesn't switch the room off when it changes back;
  - **only when**: every way of starting needs all of these (use "isn't" for
    "not while": quiet hours isn't on);
  - **while X**: rules that hold while an entity is (or isn't) in a state: do
    nothing at all, use another look (a scene or another period's look), or keep
    every light at or below a brightness. A lit room moves to the new look when a
    rule starts or ends. **House rules** do the same for chosen rooms, or every
    room (away from home, quiet hours); a room's own rules come first.
- **Someone's there over a routine** (optional, for rooms with sensors): a
  second looks table, *Someone's there*. While the room's routine runs (a timer,
  a starter, a button, lights switched on by hand), motion moves the lights set
  there to those looks, the others stay with the routine, and when the room is
  empty they fade back to the routine instead of going off: a hallway that sits
  very dim all evening and brightens as someone walks through. Each covers only
  its own period (one without uses the room's look), and in a room with sensors
  the routine runs until stopped once the room has a timer or starter. Without
  such looks a motion room works as it always has.
- **Inform** (optional, per room): some of the room's lights tell you something
  while an entity is in a state: in a call, the desk lamp purple; muted, green.
  Colour and brightness per light, optionally one of the light's own effects and
  a flash when it starts. While one holds a light nothing else in the room
  touches it (a scene look is sent without it), it shows only while the room's
  mode is live (whether or not its lights are on; holds from other integrations
  show in any mode, see "For other integrations"),
  and when it ends the light goes back to what the room is doing, or to how it
  was before. If two want the same light, the first in the list wins.
- **Lights out** (optional, any number): switch the house off at the end of the
  day, at a time, when a period starts or when an entity reaches a state (a
  bedtime switch), every day, on workdays or on chosen days. For the whole house
  (every room, and every light that's in no room, apart from groups and lights
  hidden in Home Assistant) or chosen rooms, in one of two ways:
  - **off once empty** (the default): rooms where nobody is detected go dark now;
    a room where a sensor sees someone (a presence sensor counts, even one that
    only keeps the lights on) goes fully off once it's empty, after its own
    timeout and with its own fade, instead of falling back to its routine. That
    waiting ends when the next period starts;
  - **all off now**: everything goes off, whoever is there.
  Rooms without sensors go off at once either way. Lights an Inform holds and
  power circuits are never touched, and once a room has gone off, motion works in
  it as usual. A room whose routine is live decides for itself; in a room whose
  routine is off or in log only, the Lights out reads the sensors and switches
  the lights itself. Each Lights out has its own mode (off / log only / live, log
  only to start with, so it can run beside an automation it replaces), *Check
  now* on the page says what it would do, and the page and the logbook list its
  recent runs. A house-wide *Skip the next Lights out* switch skips one run and
  then switches itself off. A room still waiting carries on after a restart or a
  reload. "Workdays" is judged on the day it runs: 01:00 on workdays covers the
  nights after Sunday to Thursday. Lights in no room skip groups and their
  members, and lights in the area of a room it is waiting for.
- **Fade-out:** lights with a native transition fade by themselves; others (KNX)
  get small brightness steps, and come back at their old level next time.
- **Per room:** a *Status* sensor (idle / lights on by motion / switched on by
  hand, with the reason, and a `layer` attribute saying what has the lights:
  `ambient` (the routine), `someone` (motion),
  `hand` (a change made by hand) or
  empty when they're off), a *Mode* select (off / log only / live; new rooms start
  in log only) and a *Light level* sensor (the held ambient value).
- **Dark Days:** a day counts as dark by comparing the light now with a
  *clear* day at the same height of the sun, so an ordinary evening or a bright
  cloudy day isn't dark. Two sources, one checked first (your choice) and the
  other when it has no answer:
  - **the weather** (default, enough on its own): the sunlight reaching the
    ground at Home Assistant's location, from [Open-Meteo](https://open-meteo.com)
    (free, no account, asked four times an hour), against a clear-sky model;
  - **a light sensor** (optional, with a backup): its 15-minute average against
    what it reads on a clear day at that sun height, learned once a day from its
    own statistics in Home Assistant's recorder (so it needs a few days, and one
    bright one, before it can answer).
  Dark Days only happen in the periods you choose (by default the ones starting
  between 06:00 and 15:00); in them, the sun being down counts as dark. Below 40 %
  of a clear day it becomes a Dark Day, above 55 % Normal again, and each holds
  for at least 20 minutes. With the weather on, less than 150 W/m² of sunlight
  on the ground is also a Dark Day, whatever a clear day would give (Normal again
  above 180 W/m²; 0 switches it off): far north in winter even a clear noon is
  darker than a grey summer day. No reading keeps the current day. A period without
  its own Dark Day look uses its Normal one, and a lit room fades to the new
  look over 10 minutes when the day turns by itself (at the room's drift time
  when you pick it by hand).
  **Brightness** (optional): on a Dark Day, a period without its own Dark Day
  look uses its Normal look at this brightness: below 100 % dims (at 50 %, a
  light at 66 % comes on at 33 %), above 100 % brightens, but only up to each
  light's maximum. Lights at their last brightness, and scenes from other apps
  (the Hue app), are left as they are; the page marks those scenes.
- **Scenes:** any Home Assistant scene can be a look. For scenes made in Home
  Assistant, Room Routines reads the settings, so lights without a native
  transition still drift in steps and the result is recognised as its own; a
  scene from another app (the Hue app) is simply turned on.
- **Suggestions:** in Live rooms, a change made by hand to lights the room
  switched on is remembered (kept 60 days, in Home Assistant's storage). Four or
  more on three or more days in four weeks, in the same period, becomes a
  suggestion: keep the room dark then, start the next period earlier (or this one
  later), or save the latest change as the look. *Not now* hides one for four
  weeks.
- **House-wide:** a *Period* select (choose one by hand to hold it until the next
  scheduled start), a *Day* select (Normal day or Dark Day, with the reading and
  the reason; choose one by hand to hold it until the next period), a *Dark Day*
  binary sensor (on on a Dark Day, for automations and dashboards; read-only, it
  follows the Day select), a *Stealth mode* switch (every motion sensor reads as
  "nobody here"; lit rooms still go dark) and a *Skip the next Lights out* switch.
- **Looks:** a new room switches every light on at its last brightness in every
  period. Set the lights how you want them and run the **Save a room look**
  action (`room_routines.set_look`) for the period; "scene" turns on a scene; "nothing" keeps
  the room dark in a period; "borrow" makes it use the previous period's look
  (on the Dark Day track, `dim`: the period's Normal look). Saving a look doesn't restart
  anything.

## For other integrations

Another integration (an alert integration, say) can show something on a room's
lights without becoming a second writer to them: it asks Room Routines to hold
them, the way a room's Informs do.

```yaml
action: room_routines.inform_start
data:
  source: alerts.washer        # your own stable id: one hold per source
  name: Washing done           # optional: shown on the page, Timeline and logbook
  lights:
    light.kitchen_island: {rgb_color: [0, 255, 0], brightness_pct: 100}
    light.kitchen_shelf: {on: false}
  flash: true                  # optional: once, when the hold starts
  effect: pulse                # optional: one of the light's own effects
```

```yaml
action: room_routines.inform_end
data:
  source: alerts.washer
```

- A look per light takes `on` (default true), `brightness_pct`,
  `color_temp_kelvin` and `rgb_color`.
- **Any room mode:** a hold shows whether the room is live, in log only or off.
  When it ends the light goes back to what the room is doing (live), or to how
  it was before the hold (log only, off, or a live room that isn't running);
  switched off by hand meanwhile, it stays off.
- Calling `inform_start` again with the same `source` changes the hold (lights it
  no longer names go back); a repeat with nothing new does nothing, so re-sending
  your state is safe. With `flash: true` it flashes when the hold starts and
  when a later call changes its lights or looks; a repeat with nothing changed
  never flashes, and a call without `flash` never does. Ending a hold (by its
  source or from the page) fires no event.
- **Priority:** the room's own Informs first, then holds (the first started
  keeps a light). A room can rank holds above some of its Informs (its settings,
  or drag the lane on the Timeline).
- Holds are kept across restarts and reloads and come back without a flash. An
  administrator can end one from the room's card.
- **Refused**, with nothing applied, if a light is in no room (switch it
  yourself) or only powers a room's lights. The optional response says which
  lights each room took: `{"rooms": {"kitchen": ["light.kitchen_island"]}}`.

Which lights are in which room: `room_routines.get_rooms` (response only)
returns `{"rooms": {<room id>: {"name", "area_id", "mode", "lights", "can_hold"}},
"holds": {<source>: {"name", "lights", "since", "rooms"}}}` (`can_hold` leaves
out power circuits). The event `room_routines_rooms_changed` fires whenever the
rooms are set up or unloaded, so cache the answer and read it again then. The
integration's stored settings are private: read rooms this way.

## Development

`core/` has no Home Assistant imports, so its tests run anywhere:

    PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/core

The full suite needs `pytest-homeassistant-custom-component`, which runs on Linux
(or WSL) only.

## More integrations

Part of a small family of Home Assistant integrations, built the same way and made to work together: see them all at [olivergill.com/home-assistant](https://olivergill.com/home-assistant/).
