"""
The firmware and the simulator are two separate implementations of the same
rule. If they drift apart, the simulator stops being evidence about the
hardware. These tests pin them together.

The firmware imports `microbit`, which does not exist off-device, so we
parse it rather than import it.
"""

import ast
import math
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))

import firefly_sim as S  # noqa: E402

FIRMWARE = ROOT / "microbit" / "firefly.py"
SRC = FIRMWARE.read_text()

SHARED_CONSTANTS = ["PERIOD_MS", "EPSILON", "B_SHAPE", "REFRACTORY_MS", "TICK_MS"]


def firmware_constants():
    return dict(re.findall(r"^([A-Z_]+)\s*=\s*([0-9.]+)", SRC, re.M))


def test_firmware_is_valid_python():
    ast.parse(SRC)


@pytest.mark.parametrize("name", SHARED_CONSTANTS)
def test_shared_constants_agree(name):
    consts = firmware_constants()
    assert name in consts, f"{name} not found in firmware"
    assert float(consts[name]) == float(getattr(S, name))


def test_phase_response_identical():
    """Recreate the firmware's scalar bump() and compare to the simulator's
    vectorised one across the whole phase range."""
    b = float(firmware_constants()["B_SHAPE"])
    eps = float(firmware_constants()["EPSILON"])
    eb_minus_1 = math.exp(b) - 1.0

    def firmware_bump(phi):
        u = math.log(1.0 + eb_minus_1 * phi) / b + eps
        if u >= 1.0:
            return 1.0
        return (math.exp(b * u) - 1.0) / eb_minus_1

    phis = np.linspace(0.0, 1.0, 1001)
    mine = np.array([firmware_bump(float(p)) for p in phis])
    theirs = S.bump(phis, eps, b)
    assert mine == pytest.approx(theirs, abs=1e-12)


def test_firmware_declares_both_coupling_modes():
    assert '"radio"' in SRC and '"optical"' in SRC
