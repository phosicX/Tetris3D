from __future__ import annotations

import math

import pytest

from tetris3d.camera import (
    DEFAULT_SENSITIVITY,
    HorizontalViewDirection,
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


def make_rig(
    *,
    sensitivity: float = DEFAULT_SENSITIVITY,
    horizontal_view_direction: HorizontalViewDirection | str = (
        HorizontalViewDirection.FOLLOW_MOUSE
    ),
) -> CameraRig:
    return CameraRig(
        target=(0.0, 0.0, 0.0),
        distance=10.0,
        yaw=0.0,
        pitch=0.0,
        sensitivity=sensitivity,
        horizontal_view_direction=horizontal_view_direction,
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
        0.5 * MOUSE_ORBIT_DEGREES_PER_UNIT
    )
    assert normal.pitch == pytest.approx(
        0.1 * MOUSE_ORBIT_DEGREES_PER_UNIT
    )
    assert fast.yaw == pytest.approx(
        0.5 * MOUSE_ORBIT_DEGREES_PER_UNIT * 2.0
    )
    assert fast.pitch == pytest.approx(
        0.1 * MOUSE_ORBIT_DEGREES_PER_UNIT * 2.0
    )


def test_default_horizontal_view_direction_is_follow_mouse() -> None:
    rig = make_rig()

    assert rig.horizontal_view_direction is (
        HorizontalViewDirection.FOLLOW_MOUSE
    )


@pytest.mark.parametrize(
    ("direction", "expected_yaw_sign"),
    [
        (HorizontalViewDirection.FOLLOW_MOUSE, 1.0),
        (HorizontalViewDirection.DRAG_SCENE, -1.0),
    ],
)
def test_mouse_horizontal_orbit_depends_on_view_direction(
    direction: HorizontalViewDirection,
    expected_yaw_sign: float,
) -> None:
    rig = make_rig(horizontal_view_direction=direction)

    rig.orbit_from_mouse(0.5, 0.1)

    assert rig.yaw == pytest.approx(
        (expected_yaw_sign * 0.5 * MOUSE_ORBIT_DEGREES_PER_UNIT) % 360.0
    )
    assert rig.pitch == pytest.approx(
        0.1 * MOUSE_ORBIT_DEGREES_PER_UNIT
    )


@pytest.mark.parametrize(
    ("direction", "camera_moves_right"),
    [
        (HorizontalViewDirection.FOLLOW_MOUSE, True),
        (HorizontalViewDirection.DRAG_SCENE, False),
    ],
)
def test_mouse_right_moves_camera_right_only_when_following_mouse(
    direction: HorizontalViewDirection,
    camera_moves_right: bool,
) -> None:
    rig = make_rig(horizontal_view_direction=direction)

    rig.orbit_from_mouse(0.25, 0.0)

    camera_x = rig.camera_position()[0]
    assert (camera_x > 0.0) is camera_moves_right
    assert (camera_x < 0.0) is not camera_moves_right


def test_keyboard_horizontal_orbit_ignores_horizontal_view_direction() -> None:
    for direction in HorizontalViewDirection:
        rig = make_rig(horizontal_view_direction=direction)

        rig.orbit_from_keyboard(1.0, 1.0, 0.0)

        assert rig.yaw == pytest.approx(KEYBOARD_YAW_DEGREES_PER_SECOND)


def test_horizontal_view_direction_can_be_changed_at_runtime() -> None:
    rig = make_rig()
    rig.horizontal_view_direction = HorizontalViewDirection.DRAG_SCENE

    rig.orbit_from_mouse(0.5, 0.0)

    assert rig.horizontal_view_direction is HorizontalViewDirection.DRAG_SCENE
    assert rig.yaw == pytest.approx(
        (-0.5 * MOUSE_ORBIT_DEGREES_PER_UNIT) % 360.0
    )


def test_unknown_horizontal_view_direction_is_rejected() -> None:
    rig = make_rig()

    with pytest.raises(ValueError):
        rig.horizontal_view_direction = "sideways"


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
