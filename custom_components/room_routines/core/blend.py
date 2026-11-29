"""Moving gradually from one period's look to the next.

A room blends from one period into the next over N minutes centred on the
changeover: half before it, half after (no more than half of either period, so
a short period isn't swallowed). At a fraction ``f`` of the way through that
window the lights sit ``f`` of the way from the first period's look to the
next one's: halfway at the changeover itself. The integration sends a fresh
blended look every few minutes with a matching transition, so the change is
too slow to notice.

Per light:

- both looks set a brightness: it moves in a straight line;
- both set a colour temperature: it moves in mireds (even to the eye);
- both set a colour: it moves through RGB;
- on in this look, off in the next: it dims towards the minimum and goes off
  when the blend ends;
- anything else (a light at its last brightness, off then on, one look with a
  colour and the other a white) can't be blended: it keeps this period's
  setting and changes at the changeover, as without blending.

A "do nothing" look, or a scene the integration can't read, can't be blended
at all: such a room just changes when the period does.

A light set by hand (``blend_held``) moves the same way over the first half,
from how it was set to where the room's look is at the changeover, when it is
let go and carries on with the room. It needs a number to move from and to: a light off, at an
unknown brightness, or set to a colour where the next look has a white (or the
other way round) stays as set and changes when the next period starts.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

from .looks import MIN_BRIGHTNESS_PCT, LightTarget, Look


def _lerp(a: float, b: float, f: float) -> float:
    return a + (b - a) * f


def _kelvin(a: int, b: int, f: float) -> int:
    mired = _lerp(1_000_000 / a, 1_000_000 / b, f)
    return round(1_000_000 / mired)


def _target(a: LightTarget, b: LightTarget | None, f: float) -> LightTarget:
    if b is None or not a.on:
        return a
    if not b.on:
        # Fading out towards the next period: down to the minimum, then off on time.
        if a.brightness_pct is None:
            return a
        return replace(a, brightness_pct=round(max(MIN_BRIGHTNESS_PCT, _lerp(a.brightness_pct, MIN_BRIGHTNESS_PCT, f)), 1))
    out = a
    if a.brightness_pct is not None and b.brightness_pct is not None:
        out = replace(out, brightness_pct=round(max(MIN_BRIGHTNESS_PCT, _lerp(a.brightness_pct, b.brightness_pct, f)), 1))
    if a.color_temp_kelvin and b.color_temp_kelvin:
        out = replace(out, color_temp_kelvin=_kelvin(a.color_temp_kelvin, b.color_temp_kelvin, f))
    elif a.rgb and b.rgb:
        out = replace(out, rgb=tuple(round(_lerp(x, y, f)) for x, y in zip(a.rgb, b.rgb, strict=True)))
    return out


def blendable(look: Look) -> bool:
    return not look.nothing and not look.scene


def blend(a: Look, b: Look, f: float) -> Look:
    """The look ``f`` (0..1) of the way from ``a`` to ``b``. A light that can't move
    gradually (or is only in ``b``) keeps ``a``'s setting until the changeover
    (``f`` 0.5), then takes ``b``'s."""
    f = min(1.0, max(0.0, f))
    if not (blendable(a) and blendable(b)) or f == 0.0:
        return a
    lights = {light: _target(t, b.lights.get(light), f) for light, t in a.lights.items()}
    if f >= 0.5:
        for light, t in b.lights.items():
            here = a.lights.get(light)
            if here is None or (here != t and _target(here, t, 1.0) == here):
                lights[light] = t  # past the changeover: what can't blend has changed
    return replace(a, lights=lights)


def blend_held(a: LightTarget, b: LightTarget | None, f: float) -> LightTarget | None:
    """A light set by hand to ``a``, ``f`` (0..1) of the way to ``b``; None if it
    can't move there gradually."""
    if b is None or not a.on or a.brightness_pct is None:
        return None
    if b.on:
        if b.brightness_pct is None:
            return None
        if (a.rgb and b.color_temp_kelvin and not b.rgb) or (a.color_temp_kelvin and b.rgb and not b.color_temp_kelvin):
            return None  # a colour and a white: no way between them
    return _target(a, b, min(1.0, max(0.0, f)))


def halves(minutes: float, before: timedelta, after: timedelta) -> tuple[timedelta, timedelta]:
    """How long a blend of ``minutes`` runs before and after the changeover: half
    each, but no more than half of the period on either side (``before``/``after``
    are those periods' lengths)."""
    half = timedelta(minutes=max(0.0, minutes)) / 2
    return min(half, before / 2), min(half, after / 2)


def fraction(now: datetime, changeover: datetime, before: timedelta, after: timedelta) -> float | None:
    """How far through a blend running ``before`` the changeover to ``after`` it
    ``now`` is (0.5 at the changeover), or None if outside it."""
    if before > timedelta(0) and changeover - before <= now < changeover:
        return 0.5 * ((now - (changeover - before)) / before)
    if after > timedelta(0) and changeover <= now < changeover + after:
        return 0.5 + 0.5 * ((now - changeover) / after)
    return None
