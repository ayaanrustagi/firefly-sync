"""
Simulator for the firefly swarm.

Runs the exact rule that ships on the micro:bits, so the algorithm can be
checked, tuned and plotted before any hardware exists. If you change the
constants here, change them in microbit/firefly.py too.

    from firefly_sim import simulate
    run = simulate(n=20, epsilon=0.12, seed=0)
    print(run.order[-1])       # ~1.0 once synchronised
"""

from dataclasses import dataclass, field
import math

import numpy as np

# Defaults mirror microbit/firefly.py
PERIOD_MS = 1000.0
EPSILON = 0.12
B_SHAPE = 3.0
REFRACTORY_MS = 250.0
TICK_MS = 20.0

_EB_MINUS_1 = math.exp(B_SHAPE) - 1.0


def _f(phi, b=B_SHAPE):
    return np.log1p((math.exp(b) - 1.0) * phi) / b


def _f_inv(u, b=B_SHAPE):
    return np.expm1(b * u) / (math.exp(b) - 1.0)


def bump(phi, epsilon=EPSILON, b=B_SHAPE):
    """Mirollo-Strogatz phase shove from one neighbour's flash."""
    u = np.minimum(1.0, _f(phi, b) + epsilon)
    return _f_inv(u, b)


def order_parameter(phases):
    """Kuramoto order parameter. 1.0 = every unit in lockstep, ~0 = scattered."""
    z = np.exp(2j * np.pi * np.asarray(phases))
    return float(np.abs(z.mean()))


@dataclass
class Run:
    times: np.ndarray                       # ms
    phases: np.ndarray                      # (steps, n)
    order: np.ndarray                       # (steps,)
    flashes: list = field(default_factory=list)   # (time_ms, unit_index)
    n: int = 0
    epsilon: float = EPSILON

    def sync_time_ms(self, threshold=0.95, hold_ms=2000.0):
        """First time the order parameter goes above threshold and stays.

        Returns None if it never settles.
        """
        need = int(hold_ms / (self.times[1] - self.times[0]))
        good = self.order >= threshold
        for i in range(len(good) - need):
            if good[i : i + need].all():
                return float(self.times[i])
        return None


def simulate(
    n=20,
    duration_ms=60_000.0,
    epsilon=EPSILON,
    period_ms=PERIOD_MS,
    period_jitter=0.0,
    refractory_ms=REFRACTORY_MS,
    tick_ms=TICK_MS,
    coupling=None,
    coupling_on_at_ms=0.0,
    seed=0,
):
    """Run the swarm.

    n                  number of micro:bits
    epsilon            coupling strength; 0 reproduces the uncoupled control
    period_jitter      fractional spread in natural period between units. Real
                       hardware is never identical, so this is the honest test.
    coupling           optional (n, n) boolean matrix, coupling[i, j] = unit i
                       can see unit j. Defaults to all-to-all.
    coupling_on_at_ms  keep the units independent until this time, then switch
                       coupling on. Mirrors pressing button B on the hardware.
    """
    rng = np.random.default_rng(seed)

    if coupling is None:
        coupling = ~np.eye(n, dtype=bool)
    coupling = np.asarray(coupling, dtype=bool)

    periods = period_ms * (1.0 + period_jitter * rng.standard_normal(n))
    periods = np.clip(periods, period_ms * 0.5, period_ms * 2.0)

    phase = rng.random(n)
    refractory_until = np.zeros(n)
    pending = np.zeros(n, dtype=int)

    steps = int(duration_ms / tick_ms)
    times = np.arange(steps) * tick_ms
    hist = np.empty((steps, n))
    order = np.empty(steps)
    flashes = []

    for s in range(steps):
        now = times[s]

        # Apply shoves banked from the previous tick, mirroring the
        # deferred-update rule in the firmware.
        active = pending > 0
        while active.any():
            idx = np.where(active & (phase < 1.0))[0]
            if idx.size == 0:
                break
            phase[idx] = bump(phase[idx], epsilon)
            pending[idx] -= 1
            active = pending > 0
        pending[:] = 0

        phase += tick_ms / periods

        fired = np.where(phase >= 1.0)[0]
        if fired.size:
            phase[fired] = 0.0
            refractory_until[fired] = now + refractory_ms
            for i in fired:
                flashes.append((now, int(i)))
            # Everyone who can see a flasher, and is not in their own
            # afterglow, banks a shove for the next tick.
            if epsilon > 0.0 and now >= coupling_on_at_ms:
                seen = coupling[:, fired].sum(axis=1)
                listening = now >= refractory_until
                pending += seen * listening

        hist[s] = phase
        order[s] = order_parameter(phase)

    return Run(times=times, phases=hist, order=order, flashes=flashes, n=n, epsilon=epsilon)


def ring_coupling(n, neighbours=2):
    """Each unit only sees the k nearest units around a circle.

    Use this to model low radio power or units spread along a table.
    """
    c = np.zeros((n, n), dtype=bool)
    for i in range(n):
        for d in range(1, neighbours + 1):
            c[i, (i + d) % n] = True
            c[i, (i - d) % n] = True
    return c
