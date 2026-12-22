from __future__ import annotations

import math

import pytest

from tetris3d.camera import (
    DEFAULT_SENSITIVITY,
    KEYBOARD_PITCH_DEGREES_PER_SECOND,
    KEYBOARD_YAW_DEGREES_PER_SECOND,
    MAX_PITCH_DEGREES,
    MAX_SENSITIVITY,
    MAX_ZOOM,
    MIN_PITCH_DEGREES,
    MIN_SENSITIVITY,
    MIN_ZOOM,
    MOUSE_ORBIT_DEGREES_PER_UNIT,
    CameraRig,
)


def make_rig(**kwargs: float) -> CameraRig:
    return CameraRig(
        target=(0.0, 0.0, 0.0),
        distance=10.0,
        yaw=0.0,
        pitch=0.0,
        **kwargs,
    )


def test_default_rig_is_unzoomed_and_uses_default_sensitivity() -> None:
    rig = make_rig()

    assert rig.zoom == 1.0
    assert rig.sensitivity == DEFAULT_SENSITIVITY == 1.0
    assert rig.yaw == 0.0
    assert rig.pitch == 0.0
    assert rig.camera_position() == pytest.approx((0.0, 0.0, 10.0))


def test_yaw_orbits_a_full_circle_without_a_limit() -> None:
    rig = make_rig()

    rig.orbit(90.0, 0.0)
    assert rig.yaw == pytest.approx(90.0)
    assert rig.camera_position() == pytest.approx((10.0, 0.0, 0.0))

    rig.orbit(360.0, 0.0)
    assert rig.yaw == pytest.approx(90.0)
    assert rig.camera_position() == pytest.approx((10.0, 0.0, 0.0))


def test_pitch_is_limited_between_its_minimum_and_maximum() -> None:
    rig = make_rig()

    rig.orbit(0.0, 10_000.0)
    assert rig.pitch == pytest.approx(MAX_PITCH_DEGREES)

    rig.orbit(0.0, -20_000.0)
    assert rig.pitch == pytest.approx(MIN_PITCH_DEGREES)


def test_zoom_is_limited_between_its_minimum_and_maximum() -> None:
    rig = make_rig()

    rig.zoom_by(10.0)
    assert rig.zoom == pytest.approx(MAX_ZOOM)

    rig.zoom_by(-10.0)
    assert rig.zoom == pytest.approx(MIN_ZOOM)

    rig.zoom_by(10.0)
    rig.zoom_by(-10.0)
    assert rig.zoom == pytest.approx(MIN_ZOOM)


def test_sensitivity_is_limited_to_its_configured_range() -> None:
    assert make_rig(sensitivity=0.0).sensitivity == pytest.approx(
        MIN_SENSITIVITY
    )
    assert make_rig(sensitivity=99.0).sensitivity == pytest.approx(
        MAX_SENSITIVITY
    )

    rig = make_rig()
    rig.sensitivity = 99.0
    assert rig.sensitivity == pytest.approx(MAX_SENSITIVITY)
    rig.sensitivity = 0.0
    assert rig.sensitivity == pytest.approx(MIN_SENSITIVITY)


def test_mouse_orbit_scales_with_sensitivity() -> None:
    normal = make_rig(sensitivity=1.0)
    fast = make_rig(sensitivity=2.0)

    normal.orbit_from_mouse(0.5, 0.1)
    fast.orbit_from_mouse(0.5, 0.1)

    assert normal.yaw == pytest.approx(
        (-0.5 * MOUSE_ORBIT_DEGREES_PER_UNIT) % 360.0
    )
    assert normal.pitch == pytest.approx(
        0.1 * MOUSE_ORBIT_DEGREES_PER_UNIT
    )
    assert fast.yaw == pytest.approx(
        (-0.5 * MOUSE_ORBIT_DEGREES_PER_UNIT * 2.0) % 360.0
    )
    assert fast.pitch == pytest.approx(
        0.1 * MOUSE_ORBIT_DEGREES_PER_UNIT * 2.0
    )


def test_keyboard_orbit_and_zoom_use_time_delta() -> None:
    rig = make_rig()

    rig.orbit_from_keyboard(1.0, 1.0, 1.0)
    assert rig.yaw == pytest.approx(KEYBOARD_YAW_DEGREES_PER_SECOND)
    assert rig.pitch == pytest.approx(KEYBOARD_PITCH_DEGREES_PER_SECOND)

    rig.zoom_from_keyboard(0.25, -1.0)
    assert rig.zoom < 1.0
    assert rig.zoom >= MIN_ZOOM


def test_camera_position_respects_zoom_pitch_and_target() -> None:
    rig = CameraRig(
        target=(1.0, 6.0, -2.0),
        distance=10.0,
        yaw=0.0,
        pitch=30.0,
        zoom=1.6,
    )

    x, y, z = rig.camera_position()

    assert x == pytest.approx(1.0)
    assert y == pytest.approx(6.0 + (10.0 / MAX_ZOOM) * math.sin(math.radians(30.0)))
    assert z == pytest.approx(
        -2.0 + (10.0 / MAX_ZOOM) * math.cos(math.radians(30.0))
    )


def test_wheel_zoom_moves_in_steps_and_stays_within_bounds() -> None:
    rig = make_rig()

    rig.zoom_from_wheel(1.0)
    assert rig.zoom > 1.0
    rig.zoom_from_wheel(-1.0)
    assert rig.zoom == pytest.approx(1.0)

    for _ in range(100):
        rig.zoom_from_wheel(1.0)
    assert rig.zoom == pytest.approx(MAX_ZOOM)

    for _ in range(200):
        rig.zoom_from_wheel(-1.0)
    assert rig.zoom == pytest.approx(MIN_ZOOM)
