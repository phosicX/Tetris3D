from __future__ import annotations

import math
from enum import StrEnum
from typing import Final

MIN_ZOOM = 0.6
MAX_ZOOM = 1.6
DEFAULT_ZOOM = 1.0
MIN_SENSITIVITY = 0.2
MAX_SENSITIVITY = 3.0
DEFAULT_SENSITIVITY = 1.0
MIN_PITCH_DEGREES = -80.0
MAX_PITCH_DEGREES = 80.0
MOUSE_ORBIT_DEGREES_PER_UNIT = 180.0
KEYBOARD_YAW_DEGREES_PER_SECOND = 90.0
KEYBOARD_PITCH_DEGREES_PER_SECOND = 60.0
KEYBOARD_ZOOM_PER_SECOND = 0.8
WHEEL_ZOOM_STEP = 0.1
SECTOR_HALF_WIDTH_DEGREES: Final[float] = 45.0


class BoardFace(StrEnum):
    """A vertical board face, named from its outward side in world space."""

    FRONT = "front"
    RIGHT = "right"
    BACK = "back"
    LEFT = "left"


class HorizontalViewDirection(StrEnum):
    """How right-button mouse drags turn the view horizontally."""

    FOLLOW_MOUSE = "follow_mouse"
    DRAG_SCENE = "drag_scene"


DEFAULT_HORIZONTAL_VIEW_DIRECTION: Final[HorizontalViewDirection] = (
    HorizontalViewDirection.FOLLOW_MOUSE
)


_FACES_BY_QUARTER_TURN: Final[tuple[BoardFace, ...]] = (
    BoardFace.FRONT,
    BoardFace.RIGHT,
    BoardFace.BACK,
    BoardFace.LEFT,
)
_FORWARD_BY_QUARTER_TURN: Final[tuple[tuple[int, int], ...]] = (
    (0, 1),
    (-1, 0),
    (0, -1),
    (1, 0),
)
# With Ursina/Panda's camera look_at(up=+Y), screen right is up x forward,
# which in rules space (x, y) is the counter-clockwise perpendicular of the
# forward delta. Keep this sign in sync with the rendered view: looking at
# the front face (yaw 0, camera on +Z), screen right is world -X.
_RIGHT_BY_QUARTER_TURN: Final[tuple[tuple[int, int], ...]] = tuple(
    (-forward_y, forward_x)
    for forward_x, forward_y in _FORWARD_BY_QUARTER_TURN
)
_FORWARD_WORLD_BY_FACE: Final[
    dict[BoardFace, tuple[float, float]]
] = {
    face: (float(forward_x), float(-forward_y))
    for face, (forward_x, forward_y) in zip(
        _FACES_BY_QUARTER_TURN, _FORWARD_BY_QUARTER_TURN, strict=True
    )
}


def _quarter_turn(yaw_degrees: float) -> int:
    # Each face owns the half-open sector [-45, +45) around its outward yaw;
    # the +45 boundary tie belongs to the next face. The modulo normalises
    # negative and multi-turn yaw values.
    return int(
        math.floor((yaw_degrees + SECTOR_HALF_WIDTH_DEGREES) / 90.0)
    ) % 4


def facing_face(yaw_degrees: float) -> BoardFace:
    """Return the board face the camera faces after snapping to an axis."""
    return _FACES_BY_QUARTER_TURN[_quarter_turn(yaw_degrees)]


def forward_delta(yaw_degrees: float) -> tuple[int, int]:
    """W movement in rules (x, y): from the facing face into the board."""
    return _FORWARD_BY_QUARTER_TURN[_quarter_turn(yaw_degrees)]


def right_delta(yaw_degrees: float) -> tuple[int, int]:
    """D movement in rules (x, y): towards the right of the screen."""
    return _RIGHT_BY_QUARTER_TURN[_quarter_turn(yaw_degrees)]


def camera_relative_moves(yaw_degrees: float) -> dict[str, tuple[int, int]]:
    """Map the four move actions to rules-space unit deltas for a yaw."""
    forward = forward_delta(yaw_degrees)
    right = right_delta(yaw_degrees)
    return {
        "move_forward": forward,
        "move_backward": (-forward[0], -forward[1]),
        "move_left": (-right[0], -right[1]),
        "move_right": right,
    }


def face_forward_world(face: BoardFace) -> tuple[float, float]:
    """World (x, z) unit direction pointing from a face into the board."""
    return _FORWARD_WORLD_BY_FACE[BoardFace(face)]


def face_right_world(face: BoardFace) -> tuple[float, float]:
    """World (x, z) unit direction to the screen right on a face."""
    forward_x, forward_z = face_forward_world(face)
    return (forward_z, -forward_x)


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


class CameraRig:
    """Orbit camera state independent of Ursina and the game rules.

    ``yaw`` is measured in degrees around the vertical axis and wraps freely.
    ``pitch`` is clamped between ``MIN_PITCH_DEGREES`` and
    ``MAX_PITCH_DEGREES``. ``zoom`` is a magnification factor: larger values
    move the camera closer to the target, clamped to ``MIN_ZOOM``..``MAX_ZOOM``.
    """

    def __init__(
        self,
        *,
        target: tuple[float, float, float] = (0.0, 0.0, 0.0),
        distance: float = 10.0,
        yaw: float = 0.0,
        pitch: float = 0.0,
        zoom: float = DEFAULT_ZOOM,
        sensitivity: float = DEFAULT_SENSITIVITY,
        horizontal_view_direction: HorizontalViewDirection | str = (
            DEFAULT_HORIZONTAL_VIEW_DIRECTION
        ),
    ) -> None:
        if distance <= 0.0:
            raise ValueError("distance must be positive")
        self._target = target
        self._base_distance = float(distance)
        self._yaw = yaw % 360.0
        self._pitch = _clamp(
            float(pitch), MIN_PITCH_DEGREES, MAX_PITCH_DEGREES
        )
        self._zoom = _clamp(float(zoom), MIN_ZOOM, MAX_ZOOM)
        self._sensitivity = _clamp(
            float(sensitivity), MIN_SENSITIVITY, MAX_SENSITIVITY
        )
        self._horizontal_view_direction = HorizontalViewDirection(
            horizontal_view_direction
        )

    @property
    def target(self) -> tuple[float, float, float]:
        return self._target

    @property
    def yaw(self) -> float:
        return self._yaw

    @property
    def pitch(self) -> float:
        return self._pitch

    @property
    def zoom(self) -> float:
        return self._zoom

    @property
    def sensitivity(self) -> float:
        return self._sensitivity

    @sensitivity.setter
    def sensitivity(self, value: float) -> None:
        self._sensitivity = _clamp(
            float(value), MIN_SENSITIVITY, MAX_SENSITIVITY
        )

    @property
    def horizontal_view_direction(self) -> HorizontalViewDirection:
        return self._horizontal_view_direction

    @horizontal_view_direction.setter
    def horizontal_view_direction(
        self, value: HorizontalViewDirection | str
    ) -> None:
        self._horizontal_view_direction = HorizontalViewDirection(value)

    def orbit(self, yaw_delta: float, pitch_delta: float) -> None:
        self._yaw = (self._yaw + yaw_delta) % 360.0
        self._pitch = _clamp(
            self._pitch + pitch_delta,
            MIN_PITCH_DEGREES,
            MAX_PITCH_DEGREES,
        )

    def orbit_from_mouse(self, dx: float, dy: float) -> None:
        scale = MOUSE_ORBIT_DEGREES_PER_UNIT * self._sensitivity
        follow_mouse = (
            self._horizontal_view_direction
            is HorizontalViewDirection.FOLLOW_MOUSE
        )
        horizontal_sign = 1.0 if follow_mouse else -1.0
        self.orbit(horizontal_sign * dx * scale, dy * scale)

    def orbit_from_keyboard(
        self,
        dt_seconds: float,
        yaw_direction: float,
        pitch_direction: float,
    ) -> None:
        self.orbit(
            yaw_direction * KEYBOARD_YAW_DEGREES_PER_SECOND * dt_seconds,
            pitch_direction
            * KEYBOARD_PITCH_DEGREES_PER_SECOND
            * dt_seconds,
        )

    def zoom_by(self, delta: float) -> None:
        self._zoom = _clamp(self._zoom + delta, MIN_ZOOM, MAX_ZOOM)

    def zoom_from_wheel(self, steps: float) -> None:
        self.zoom_by(steps * WHEEL_ZOOM_STEP)

    def zoom_from_keyboard(
        self, dt_seconds: float, direction: float
    ) -> None:
        self.zoom_by(direction * KEYBOARD_ZOOM_PER_SECOND * dt_seconds)

    def camera_position(self) -> tuple[float, float, float]:
        distance = self._base_distance / self._zoom
        yaw = math.radians(self._yaw)
        pitch = math.radians(self._pitch)
        horizontal = distance * math.cos(pitch)
        tx, ty, tz = self._target
        return (
            tx + horizontal * math.sin(yaw),
            ty + distance * math.sin(pitch),
            tz + horizontal * math.cos(yaw),
        )
