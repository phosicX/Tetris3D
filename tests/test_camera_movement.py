from __future__ import annotations

import math

import pytest

from tetris3d.camera import (
    BoardFace,
    CameraRig,
    camera_relative_moves,
    face_forward_world,
    face_right_world,
    facing_face,
    forward_delta,
    right_delta,
)
from tetris3d.rules.shapes import TetracubeKind
from tests.helpers import make_session


@pytest.mark.parametrize(
    ("yaw", "face", "forward", "right"),
    [
        (0.0, BoardFace.FRONT, (0, 1), (-1, 0)),
        (90.0, BoardFace.RIGHT, (-1, 0), (0, -1)),
        (180.0, BoardFace.BACK, (0, -1), (1, 0)),
        (270.0, BoardFace.LEFT, (1, 0), (0, 1)),
        (360.0, BoardFace.FRONT, (0, 1), (-1, 0)),
        (-90.0, BoardFace.LEFT, (1, 0), (0, 1)),
        (720.0, BoardFace.FRONT, (0, 1), (-1, 0)),
    ],
)
def test_each_face_maps_wasd_to_its_board_axes(
    yaw: float,
    face: BoardFace,
    forward: tuple[int, int],
    right: tuple[int, int],
) -> None:
    assert facing_face(yaw) is face
    assert forward_delta(yaw) == forward
    assert right_delta(yaw) == right
    assert camera_relative_moves(yaw) == {
        "move_forward": forward,
        "move_backward": (-forward[0], -forward[1]),
        "move_left": (-right[0], -right[1]),
        "move_right": right,
    }


@pytest.mark.parametrize(
    ("yaw", "face"),
    [
        (0.0, BoardFace.FRONT),
        (44.999, BoardFace.FRONT),
        (45.0, BoardFace.RIGHT),
        (45.001, BoardFace.RIGHT),
        (90.0, BoardFace.RIGHT),
        (134.999, BoardFace.RIGHT),
        (135.0, BoardFace.BACK),
        (180.0, BoardFace.BACK),
        (224.999, BoardFace.BACK),
        (225.0, BoardFace.LEFT),
        (270.0, BoardFace.LEFT),
        (314.999, BoardFace.LEFT),
        (315.0, BoardFace.FRONT),
        (359.999, BoardFace.FRONT),
        (-44.999, BoardFace.FRONT),
        (-45.0, BoardFace.FRONT),
        (-45.001, BoardFace.LEFT),
        (-134.999, BoardFace.LEFT),
        (-135.0, BoardFace.LEFT),
        (-135.001, BoardFace.BACK),
    ],
)
def test_each_face_owns_a_half_open_45_degree_sector(
    yaw: float, face: BoardFace
) -> None:
    assert facing_face(yaw) is face


@pytest.mark.parametrize(
    "yaw",
    [0.0, 15.0, 30.0, 44.0, 46.0, 89.0, 91.0, 150.0, 179.0, 260.0, 300.0],
)
def test_forward_is_the_cardinal_direction_closest_to_camera_to_center(
    yaw: float,
) -> None:
    rig = CameraRig(
        target=(0.0, 0.0, 0.0), distance=10.0, yaw=yaw, pitch=0.0
    )
    camera_x, _, camera_z = rig.camera_position()
    to_center = (-camera_x, -camera_z)
    candidates = ((0, 1), (-1, 0), (0, -1), (1, 0))

    def alignment(delta: tuple[int, int]) -> float:
        dx, dy = delta
        # A rules delta (dx, dy) is world (x, z) = (dx, -dy).
        return to_center[0] * dx + to_center[1] * (-dy)

    chosen = forward_delta(yaw)
    assert alignment(chosen) == pytest.approx(
        max(alignment(candidate) for candidate in candidates)
    )


@pytest.mark.parametrize(
    "yaw", [0.0, 30.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0]
)
def test_screen_right_is_perpendicular_to_forward_in_rules_space(
    yaw: float,
) -> None:
    forward_x, forward_y = forward_delta(yaw)
    assert right_delta(yaw) == (-forward_y, forward_x)


@pytest.mark.parametrize(
    "yaw", [0.0, 30.0, 60.0, 90.0, 150.0, 180.0, 225.0, 270.0, 315.0]
)
def test_right_delta_matches_ursina_camera_right_vector(yaw: float) -> None:
    """Screen right must agree with the rendered camera, not just algebra."""
    rig = CameraRig(
        target=(0.0, 0.0, 0.0), distance=10.0, yaw=yaw, pitch=0.0
    )
    cam_x, _, cam_z = rig.camera_position()
    length = math.hypot(cam_x, cam_z)
    forward_x, forward_z = -cam_x / length, -cam_z / length
    # Ursina/Panda look_at(up=+Y): screen right = up x forward.
    right_world_x, right_world_z = forward_z, -forward_x
    dx, dy = right_delta(yaw)
    # A rules delta (dx, dy) is world (x, z) = (dx, -dy).
    dot = dx * right_world_x + (-dy) * right_world_z
    assert dot > 0.0


@pytest.mark.parametrize(
    ("yaw", "face", "forward_world", "right_world"),
    [
        (0.0, BoardFace.FRONT, (0.0, -1.0), (-1.0, 0.0)),
        (90.0, BoardFace.RIGHT, (-1.0, 0.0), (0.0, 1.0)),
        (180.0, BoardFace.BACK, (0.0, 1.0), (1.0, 0.0)),
        (270.0, BoardFace.LEFT, (1.0, 0.0), (0.0, -1.0)),
    ],
)
def test_face_world_vectors_match_the_rules_space_deltas(
    yaw: float,
    face: BoardFace,
    forward_world: tuple[float, float],
    right_world: tuple[float, float],
) -> None:
    assert facing_face(yaw) is face
    assert face_forward_world(face) == forward_world
    assert face_right_world(face) == right_world
    assert forward_delta(yaw) == (
        int(forward_world[0]),
        int(-forward_world[1]),
    )
    assert right_delta(yaw) == (int(right_world[0]), int(-right_world[1]))


def test_movement_mapping_follows_camera_orbit_in_real_time() -> None:
    rig = CameraRig(
        target=(0.0, 0.0, 0.0), distance=10.0, yaw=0.0, pitch=0.0
    )
    assert camera_relative_moves(rig.yaw)["move_forward"] == (0, 1)

    rig.orbit(60.0, 0.0)
    assert facing_face(rig.yaw) is BoardFace.RIGHT
    assert camera_relative_moves(rig.yaw) == {
        "move_forward": (-1, 0),
        "move_backward": (1, 0),
        "move_left": (0, 1),
        "move_right": (0, -1),
    }

    rig.orbit(100.0, 0.0)
    assert facing_face(rig.yaw) is BoardFace.BACK
    assert camera_relative_moves(rig.yaw)["move_forward"] == (0, -1)
    assert camera_relative_moves(rig.yaw)["move_right"] == (1, 0)

    rig.orbit(100.0, 0.0)
    assert facing_face(rig.yaw) is BoardFace.LEFT
    assert camera_relative_moves(rig.yaw)["move_forward"] == (1, 0)
    assert camera_relative_moves(rig.yaw)["move_right"] == (0, 1)

    rig.orbit(100.0, 0.0)
    assert facing_face(rig.yaw) is BoardFace.FRONT
    assert camera_relative_moves(rig.yaw)["move_forward"] == (0, 1)

    rig.orbit(0.0, 30.0)
    rig.zoom_by(0.2)
    assert camera_relative_moves(rig.yaw)["move_right"] == (-1, 0)


def test_camera_relative_deltas_drive_the_unchanged_rules_core() -> None:
    session = make_session(TetracubeKind.O)
    assert session.snapshot().active_tetracube is not None
    assert session.snapshot().active_tetracube.anchor == (1, 1, 11)

    moves = camera_relative_moves(90.0)

    assert session.move(*moves["move_forward"]) is True
    assert session.snapshot().active_tetracube.anchor == (0, 1, 11)
    assert session.move(*moves["move_right"]) is True
    assert session.snapshot().active_tetracube.anchor == (0, 0, 11)
