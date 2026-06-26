"""
Firefly sync - pulse-coupled oscillators on a micro:bit swarm.

Flash this same file onto every micro:bit. Each one starts with a random
phase and blinks on its own. Within a minute or so they all blink together,
using the same rule real fireflies use: see a neighbour flash, nudge your
own timer forward a little.

The maths is Mirollo & Strogatz (1990), "Synchronization of pulse-coupled
biological oscillators". Their theorem: if the phase-response curve is
concave and increasing, a population of these oscillators converges to
synchrony from almost any starting condition.

Controls
    A          re-randomise this unit's phase (restart the demo)
    B          toggle coupling on/off (off = the control condition)
    A + B      toggle optical mode (see COUPLING_MODE below)

Requires micro:bit V1 or V2, MicroPython.
"""

from microbit import *
import radio
import math
import random

# ----------------------------------------------------------------------
# Tuning
# ----------------------------------------------------------------------

PERIOD_MS = 1000        # natural blink period of one lonely firefly
EPSILON = 0.12          # coupling strength: how hard a neighbour's flash
                        # shoves your phase. 0 = independent, higher =
                        # faster sync but jumpier.
B_SHAPE = 3.0           # curvature of the phase-response curve. Must be
                        # > 0 for the convergence theorem to hold.
REFRACTORY_MS = 250     # ignore incoming flashes for this long after your
                        # own. Without this the swarm echoes itself into a
                        # feedback storm.
FLASH_MS = 70           # how long the LEDs stay lit per flash
TICK_MS = 20            # main loop resolution

RADIO_GROUP = 7         # all units must agree
RADIO_POWER = 6         # 0-7. Lower = shorter range = more interesting
                        # spatial patterns, since coupling becomes local.

# "radio"   - flashes are announced over 2.4GHz. Reliable. Start here.
# "optical" - units actually watch each other with the LED array used as a
#             light sensor, like real fireflies. Truer to the biology and
#             much more finicky: units must face each other, 5-15cm apart,
#             in a dim room.
COUPLING_MODE = "radio"

LIGHT_MARGIN = 25       # optical mode: how far above the rolling ambient
                        # baseline counts as "I saw a flash"
BASELINE_DECAY = 0.02   # optical mode: how fast the ambient baseline tracks

# ----------------------------------------------------------------------
# Phase-response curve
# ----------------------------------------------------------------------
#
# Mirollo-Strogatz model a firefly as a charging capacitor. Phase phi runs
# 0 -> 1, and the "voltage" is a concave function f(phi). A neighbour's
# flash adds a fixed amount to the voltage, not to the phase, which is what
# makes the response curve concave and the whole thing converge.
#
#   f(phi)   = ln(1 + (e^b - 1) * phi) / b
#   f^-1(u)  = (e^(b*u) - 1) / (e^b - 1)
#
# On seeing a flash:  phi <- f^-1( min(1, f(phi) + epsilon) )

_EB_MINUS_1 = math.exp(B_SHAPE) - 1.0


def _f(phi):
    return math.log(1.0 + _EB_MINUS_1 * phi) / B_SHAPE


def _f_inv(u):
    return (math.exp(B_SHAPE * u) - 1.0) / _EB_MINUS_1


def bump(phi):
    """Apply one neighbour's flash to our phase."""
    u = _f(phi) + EPSILON
    if u >= 1.0:
        return 1.0
    return _f_inv(u)


# ----------------------------------------------------------------------
# State
# ----------------------------------------------------------------------

phase = random.random()          # where we are in our cycle, 0 -> 1
coupled = True                   # is the coupling rule switched on
mode = COUPLING_MODE
flash_until = 0                  # non-zero while our LEDs are lit
refractory_until = 0             # ignore neighbours until this time
pending_bumps = 0                # deferred phase shoves, see below
light_baseline = 0               # optical mode: rolling ambient level
was_bright = False               # optical mode: edge detector

radio.on()
radio.config(group=RADIO_GROUP, power=RADIO_POWER, queue=8, length=4)

if mode == "optical":
    light_baseline = display.read_light_level()

_last = running_time()


def start_flash(now):
    """Light up and tell everyone."""
    global flash_until, refractory_until
    display.show(Image("99999:99999:99999:99999:99999"))
    flash_until = now + FLASH_MS
    refractory_until = now + REFRACTORY_MS
    if mode == "radio":
        radio.send("f")


def saw_neighbour_flash(now):
    """Register a neighbour's flash, unless we are in our own afterglow.

    The shove is deferred rather than applied immediately. This is the
    Reachback Firefly Algorithm fix (Werner-Allen et al. 2005): applying
    it live means a flash you triggered comes back and re-triggers you,
    and the swarm rings like feedback instead of settling.
    """
    global pending_bumps
    if now < refractory_until:
        return
    if not coupled:
        return
    pending_bumps += 1


while True:
    now = running_time()
    dt = now - _last
    _last = now

    # --- buttons ------------------------------------------------------
    a = button_a.was_pressed()
    b = button_b.was_pressed()
    if a and b:
        mode = "optical" if mode == "radio" else "radio"
        if mode == "optical":
            light_baseline = display.read_light_level()
        display.scroll("OPT" if mode == "optical" else "RF", delay=60)
    elif a:
        phase = random.random()
    elif b:
        coupled = not coupled
        display.scroll("ON" if coupled else "OFF", delay=60)

    # --- listen -------------------------------------------------------
    if mode == "radio":
        while True:
            msg = radio.receive()
            if msg is None:
                break
            if msg == "f":
                saw_neighbour_flash(now)
    else:
        # Optical: the LED array doubles as a photodiode. We can only
        # read it when our own display is dark, otherwise we just see
        # ourselves.
        if flash_until == 0:
            level = display.read_light_level()
            light_baseline += (level - light_baseline) * BASELINE_DECAY
            bright = level > light_baseline + LIGHT_MARGIN
            if bright and not was_bright:
                saw_neighbour_flash(now)
            was_bright = bright

    # --- advance ------------------------------------------------------
    phase += dt / PERIOD_MS

    # Apply deferred shoves from neighbours seen during this cycle.
    while pending_bumps > 0 and phase < 1.0:
        phase = bump(phase)
        pending_bumps -= 1
    if phase < 1.0:
        pending_bumps = 0

    # --- flash --------------------------------------------------------
    if phase >= 1.0:
        phase = 0.0
        pending_bumps = 0
        start_flash(now)

    if flash_until and now >= flash_until:
        display.clear()
        flash_until = 0

    sleep(TICK_MS)
