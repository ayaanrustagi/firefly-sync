"""
Does the rule actually synchronise? These tests are the evidence.

    python3 -m pytest tests -q
"""

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim"))

from firefly_sim import (  # noqa: E402
    _f,
    bump,
    order_parameter,
    ring_coupling,
    simulate,
)


def test_bump_moves_phase_forward():
    for phi in [0.0, 0.25, 0.5, 0.9]:
        assert bump(phi) > phi


def test_bump_stays_in_range():
    phi = np.linspace(0.0, 1.0, 101)
    out = bump(phi)
    assert (out >= 0.0).all()
    assert (out <= 1.0 + 1e-12).all()


def test_charging_curve_is_concave():
    """The Mirollo-Strogatz proof needs the *charging curve* f to be concave
    and increasing. That is the hypothesis of their theorem."""
    phi = np.linspace(0.0, 1.0, 400)
    f = _f(phi)
    assert (np.diff(f) > 0).all()
    second_derivative = np.gradient(np.gradient(f, phi), phi)
    assert (second_derivative[1:-1] < 0).all()


def test_phase_map_is_affine_and_expanding():
    """A pleasant consequence of this particular f: the induced phase map is
    exactly affine below saturation,

        bump(phi) = (e^(b*eps) - 1)/(e^b - 1)  +  phi * e^(b*eps)

    with slope e^(b*eps) > 1. That expansion is what pulls the swarm
    together - gaps between units grow each cycle until they collide at the
    firing threshold and lock."""
    eps, b = 0.12, 3.0
    slope = math.exp(b * eps)
    offset = (math.exp(b * eps) - 1.0) / (math.exp(b) - 1.0)

    phi = np.linspace(0.0, 0.6, 50)   # stay below the clip at 1.0
    assert bump(phi, eps, b) == pytest.approx(offset + slope * phi, rel=1e-9)
    assert slope > 1.0


def test_uncoupled_swarm_does_not_synchronise():
    """The control condition. Without coupling, identical timers keep their
    initial spread forever."""
    run = simulate(n=20, epsilon=0.0, duration_ms=60_000, seed=1)
    assert run.sync_time_ms() is None
    assert run.order[-1] < 0.5


def test_coupled_swarm_synchronises():
    run = simulate(n=20, epsilon=0.12, duration_ms=60_000, seed=1)
    assert run.order[-1] > 0.95
    assert run.sync_time_ms() is not None


@pytest.mark.parametrize("seed", range(8))
def test_synchronises_from_many_starting_conditions(seed):
    """'Almost every initial condition' is the actual claim in the theorem."""
    run = simulate(n=15, epsilon=0.12, duration_ms=90_000, seed=seed)
    assert run.order[-1] > 0.9


def test_survives_mismatched_hardware():
    """Real micro:bits do not share a clock. 3% spread in natural period."""
    run = simulate(
        n=20, epsilon=0.12, period_jitter=0.03, duration_ms=90_000, seed=3
    )
    assert run.order[-1] > 0.85


def test_stronger_coupling_synchronises_faster():
    slow = simulate(n=20, epsilon=0.05, duration_ms=120_000, seed=2)
    fast = simulate(n=20, epsilon=0.20, duration_ms=120_000, seed=2)
    assert fast.sync_time_ms() < slow.sync_time_ms()


def test_local_coupling_still_synchronises():
    """Units that can only see their immediate neighbours still get there,
    just slower. This is the low-radio-power case."""
    n = 20
    run = simulate(
        n=n,
        epsilon=0.12,
        coupling=ring_coupling(n, neighbours=2),
        duration_ms=180_000,
        seed=4,
    )
    assert run.order[-1] > 0.85


def test_order_parameter_extremes():
    assert order_parameter(np.zeros(10)) == pytest.approx(1.0)
    assert order_parameter(np.linspace(0, 1, 11)[:-1]) < 1e-9
