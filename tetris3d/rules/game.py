from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from tetris3d.rules.difficulty import (
    DEFAULT_DIFFICULTY_CURVES,
    Difficulty,
    FallSpeedCurve,
)
from tetris3d.rules.modes import (
    GameMode,
    validate_time_limit_seconds,
)
from tetris3d.rules.shapes import SHAPES, Cell, TetracubeKind
from tetris3d.rules.sources import ShuffledTetracubeSource, TetracubeSource

BOARD_WIDTH = 5
BOARD_DEPTH = 5
BOARD_HEIGHT = 12
DEFAULT_FALL_INTERVAL_MS = DEFAULT_DIFFICULTY_CURVES[
    Difficulty.NORMAL
].initial_interval_ms
GROUNDED_LOCK_MS = 500
MAX_LOCK_RESETS = 15
SOFT_DROP_SPEEDUP = 20
LAYER_CLEAR_POINTS: dict[int, int] = {
    1: 100,
    2: 300,
    3: 500,
    4: 800,
}
COMBO_BONUS_STEP = 50


class RotationAxis(StrEnum):
    X = "x"
    Y = "y"
    Z = "z"


KICK_OFFSETS: tuple[Cell, ...] = (
    (0, 0, 1),
    (1, 0, 0),
    (-1, 0, 0),
    (0, 1, 0),
    (0, -1, 0),
    (0, 0, -1),
    (1, 0, 1),
    (-1, 0, 1),
    (0, 1, 1),
    (0, -1, 1),
    (1, 1, 0),
    (-1, 1, 0),
    (1, -1, 0),
    (-1, -1, 0),
    (1, 0, -1),
    (-1, 0, -1),
    (0, 1, -1),
    (0, -1, -1),
    (1, 1, 1),
    (-1, 1, 1),
    (1, -1, 1),
    (-1, -1, 1),
    (1, 1, -1),
    (-1, 1, -1),
    (1, -1, -1),
    (-1, -1, -1),
)


class EndReason(StrEnum):
    TOP_OUT = "top_out"
    TIME_UP = "time_up"


class GameEventKind(StrEnum):
    ROTATE = "rotate"
    LOCK = "lock"
    LAYER_CLEAR = "layer_clear"
    COMBO = "combo"
    TOP_OUT = "top_out"
    TIME_UP = "time_up"


@dataclass(frozen=True)
class GameEvent:
    """A one-shot gameplay occurrence for audio and visual feedback."""

    kind: GameEventKind
    cleared_layers: tuple[int, ...] = ()
    combo: int = 0


@dataclass(frozen=True)
class ActiveTetracube:
    """The 落块 currently being controlled.

    ``anchor`` is the minimum (x, y, z) cell of its current placement.
    ``pivot`` is the lattice vertex rotations turn around; it moves with the
    tetracube but stays fixed while it rotates.
    """

    kind: TetracubeKind
    anchor: Cell
    cells: frozenset[Cell]
    pivot: Cell


@dataclass(frozen=True)
class LockedCube:
    cell: Cell
    kind: TetracubeKind


@dataclass(frozen=True)
class GameSnapshot:
    board_width: int
    board_depth: int
    board_height: int
    active_tetracube: ActiveTetracube | None
    ghost_tetracube: ActiveTetracube | None
    locked_cubes: frozenset[LockedCube]
    next_kind: TetracubeKind | None
    held_kind: TetracubeKind | None
    hold_used: bool
    game_over: bool
    end_reason: EndReason | None
    total_cleared_layers: int
    score: int
    level: int
    combo: int
    combo_bonus: int
    max_combo: int
    difficulty: Difficulty
    mode: GameMode
    duration_seconds: int | None
    remaining_time_ms: int | None
    elapsed_time_ms: int
    paused: bool


def _spawn_cells(kind: TetracubeKind) -> tuple[Cell, frozenset[Cell]]:
    cells = SHAPES[kind]
    width = max(x for x, _, _ in cells) + 1
    depth = max(y for _, y, _ in cells) + 1
    height = max(z for _, _, z in cells) + 1
    anchor = (
        (BOARD_WIDTH - width) // 2,
        (BOARD_DEPTH - depth) // 2,
        BOARD_HEIGHT - height,
    )
    placed = frozenset(
        (anchor[0] + x, anchor[1] + y, anchor[2] + z) for x, y, z in cells
    )
    return anchor, placed


def _rotation_pivot(cells: frozenset[Cell]) -> Cell:
    xs = [x for x, _, _ in cells]
    ys = [y for _, y, _ in cells]
    zs = [z for _, _, z in cells]
    return (
        (min(xs) + max(xs) + 1) // 2,
        (min(ys) + max(ys) + 1) // 2,
        (min(zs) + max(zs) + 1) // 2,
    )


def _anchor(cells: frozenset[Cell]) -> Cell:
    return (
        min(x for x, _, _ in cells),
        min(y for _, y, _ in cells),
        min(z for _, _, z in cells),
    )


def _rotate_cells(
    cells: frozenset[Cell],
    pivot: Cell,
    axis: RotationAxis,
    direction: int,
) -> frozenset[Cell]:
    px, py, pz = pivot
    rotated: list[Cell] = []
    for x, y, z in cells:
        # Doubled cell-centre coordinates keep quarter turns on the grid.
        rx = 2 * x + 1 - 2 * px
        ry = 2 * y + 1 - 2 * py
        rz = 2 * z + 1 - 2 * pz
        if axis == RotationAxis.X:
            if direction == 1:
                ry, rz = -rz, ry
            else:
                ry, rz = rz, -ry
        elif axis == RotationAxis.Y:
            if direction == 1:
                rx, rz = rz, -rx
            else:
                rx, rz = -rz, rx
        else:
            if direction == 1:
                rx, ry = -ry, rx
            else:
                rx, ry = ry, -rx
        rotated.append(
            (
                (rx + 2 * px - 1) // 2,
                (ry + 2 * py - 1) // 2,
                (rz + 2 * pz - 1) // 2,
            )
        )
    return frozenset(rotated)


class GameSession:
    """Ursina-independent rules for one game."""

    def __init__(
        self,
        *,
        tetracube_source: TetracubeSource | None = None,
        difficulty: Difficulty = Difficulty.NORMAL,
        difficulty_curves: Mapping[Difficulty, FallSpeedCurve] | None = None,
        fall_interval_ms: int | None = None,
        kick_offsets: Sequence[Cell] | None = None,
        mode: GameMode = GameMode.ENDLESS,
        duration_seconds: int | None = None,
    ) -> None:
        if fall_interval_ms is not None and fall_interval_ms <= 0:
            raise ValueError("fall_interval_ms must be positive")
        self._difficulty = Difficulty(difficulty)
        curves = dict(DEFAULT_DIFFICULTY_CURVES)
        if difficulty_curves is not None:
            curves.update(difficulty_curves)
        self._difficulty_curves = curves
        self._mode = GameMode(mode)
        if self._mode is GameMode.TIMED:
            if duration_seconds is None:
                raise ValueError("duration_seconds is required in timed mode")
            self._duration_seconds: int | None = validate_time_limit_seconds(
                duration_seconds
            )
            self._remaining_time_ms: float | None = float(
                self._duration_seconds * 1000
            )
        else:
            if duration_seconds is not None:
                raise ValueError(
                    "duration_seconds is only valid in timed mode"
                )
            self._duration_seconds = None
            self._remaining_time_ms = None
        self._tetracube_source = (
            tetracube_source or ShuffledTetracubeSource()
        )
        self._fall_interval_ms = fall_interval_ms
        self._kick_offsets: tuple[Cell, ...] = tuple(
            KICK_OFFSETS if kick_offsets is None else kick_offsets
        )
        self._locked: dict[Cell, TetracubeKind] = {}
        self._active: ActiveTetracube | None = None
        self._next_kind: TetracubeKind | None = (
            self._tetracube_source.next_kind()
        )
        self._held_kind: TetracubeKind | None = None
        self._hold_used = False
        self._game_over = False
        self._end_reason: EndReason | None = None
        self._total_cleared_layers = 0
        self._score = 0
        self._combo = 0
        self._combo_bonus = 0
        self._max_combo = 0
        self._elapsed_time_ms = 0.0
        self._paused = False
        self._fall_elapsed_ms = 0.0
        self._lock_elapsed_ms = 0.0
        self._lock_resets = 0
        self._soft_drop = False
        self._events: list[GameEvent] = []
        self._spawn_next_tetracube()

    def snapshot(self) -> GameSnapshot:
        return GameSnapshot(
            board_width=BOARD_WIDTH,
            board_depth=BOARD_DEPTH,
            board_height=BOARD_HEIGHT,
            active_tetracube=self._active,
            ghost_tetracube=self._ghost_tetracube(),
            locked_cubes=frozenset(
                LockedCube(cell=cell, kind=kind)
                for cell, kind in self._locked.items()
            ),
            next_kind=self._next_kind,
            held_kind=self._held_kind,
            hold_used=self._hold_used,
            game_over=self._game_over,
            end_reason=self._end_reason,
            total_cleared_layers=self._total_cleared_layers,
            score=self._score,
            level=self._level,
            combo=self._combo,
            combo_bonus=self._combo_bonus,
            max_combo=self._max_combo,
            difficulty=self._difficulty,
            mode=self._mode,
            duration_seconds=self._duration_seconds,
            remaining_time_ms=(
                None
                if self._remaining_time_ms is None
                else max(
                    0,
                    math.ceil(self._remaining_time_ms - 1e-9),
                )
            ),
            elapsed_time_ms=max(0, int(self._elapsed_time_ms + 1e-9)),
            paused=self._paused,
        )

    def _ghost_tetracube(self) -> ActiveTetracube | None:
        """Project the active tetracube straight down to its landing spot."""
        if self._active is None:
            return None
        drop = 0
        while True:
            shifted = frozenset(
                (x, y, z - drop - 1)
                for x, y, z in self._active.cells
            )
            if not self._fits(shifted):
                break
            drop += 1
        if drop == 0:
            return self._active
        anchor = self._active.anchor
        pivot = self._active.pivot
        return ActiveTetracube(
            kind=self._active.kind,
            anchor=(anchor[0], anchor[1], anchor[2] - drop),
            cells=frozenset(
                (x, y, z - drop) for x, y, z in self._active.cells
            ),
            pivot=(pivot[0], pivot[1], pivot[2] - drop),
        )

    def drain_events(self) -> tuple[GameEvent, ...]:
        """Return and clear the one-shot events since the last drain."""
        events = tuple(self._events)
        self._events.clear()
        return events

    def _emit(self, event: GameEvent) -> None:
        self._events.append(event)

    def tick(self, elapsed_ms: int) -> None:
        """Advance simulated time by ``elapsed_ms`` milliseconds."""
        if elapsed_ms < 0:
            raise ValueError("elapsed_ms must not be negative")
        if self._game_over or self._paused or self._active is None:
            return
        requested = float(elapsed_ms)
        if requested <= 0.0:
            return
        if self._remaining_time_ms is not None:
            if self._remaining_time_ms <= 1e-9:
                self._end_time_up()
                return
            budget = min(requested, self._remaining_time_ms)
            deadline_capped = self._remaining_time_ms <= requested + 1e-9
        else:
            budget = requested
            deadline_capped = False

        consumed = 0.0
        while (
            consumed < budget - 1e-9
            and not self._game_over
            and self._active is not None
        ):
            available = budget - consumed
            if self._is_grounded():
                time_to_event = GROUNDED_LOCK_MS - self._lock_elapsed_ms
                if time_to_event <= 1e-9:
                    self._lock_active()
                    continue
                grounded = True
            else:
                interval = self._effective_fall_interval_ms()
                time_to_event = interval - self._fall_elapsed_ms
                if time_to_event <= 1e-9:
                    self._fall_elapsed_ms = 0.0
                    self._fall_one_cell()
                    continue
                grounded = False

            if (
                time_to_event > available + 1e-9
                or deadline_capped
                and time_to_event >= available - 1e-9
            ):
                if grounded:
                    self._lock_elapsed_ms += available
                else:
                    self._fall_elapsed_ms += available
                consumed += available
                break

            if grounded:
                self._lock_elapsed_ms += time_to_event
                consumed += time_to_event
                self._lock_active()
            else:
                self._fall_elapsed_ms += time_to_event
                consumed += time_to_event
                self._fall_elapsed_ms = max(
                    0.0, self._fall_elapsed_ms - interval
                )
                self._fall_one_cell()

        self._elapsed_time_ms += consumed
        if self._remaining_time_ms is not None:
            self._remaining_time_ms = max(
                0.0, self._remaining_time_ms - consumed
            )
            if self._remaining_time_ms <= 1e-9:
                self._remaining_time_ms = 0.0
                self._end_time_up()

    def _end_time_up(self) -> None:
        self._active = None
        self._next_kind = None
        self._game_over = True
        self._end_reason = EndReason.TIME_UP
        self._paused = False
        self._emit(GameEvent(GameEventKind.TIME_UP))

    def pause(self) -> bool:
        """Freeze gameplay and the timer. Returns whether state changed."""
        if self._game_over or self._paused:
            return False
        self._paused = True
        return True

    def resume(self) -> bool:
        """Resume a paused game. Returns whether state changed."""
        if self._game_over or not self._paused:
            return False
        self._paused = False
        return True

    def toggle_pause(self) -> bool:
        """Toggle pause for an active game. Returns whether state changed."""
        if self._game_over:
            return False
        self._paused = not self._paused
        return True

    def move(self, dx: int, dy: int) -> bool:
        """Move the active tetracube one cell along x or y.

        Returns whether it moved. A blocked move leaves it unchanged.
        """
        if abs(dx) + abs(dy) != 1:
            raise ValueError("move takes exactly one unit step along x or y")
        if self._game_over or self._paused or self._active is None:
            return False
        was_grounded = self._is_grounded()
        if not self._try_shift(dx, dy, 0):
            return False
        self._update_grounded_lock_after_adjustment(was_grounded)
        return True

    def set_soft_drop(self, held: bool) -> None:
        """Set whether soft drop is being held."""
        if self._game_over or self._paused:
            return
        self._soft_drop = held

    def hard_drop(self) -> None:
        """Drop the active tetracube to its lowest position and lock it."""
        if self._game_over or self._paused or self._active is None:
            return
        cells_dropped = 0
        while self._try_shift(0, 0, -1):
            cells_dropped += 1
        self._score += 2 * cells_dropped
        self._lock_active()
        self._fall_elapsed_ms = 0

    def hold(self) -> bool:
        """Keep the active tetracube in the hold slot or swap it with it.

        Each tetracube can be held at most once. Returns whether the hold
        was accepted.
        """
        if (
            self._game_over
            or self._paused
            or self._active is None
            or self._hold_used
        ):
            return False
        current_kind = self._active.kind
        if self._held_kind is None:
            self._held_kind = current_kind
            if not self._spawn_next_tetracube():
                return False
            self._hold_used = True
            return True
        held_kind = self._held_kind
        self._held_kind = current_kind
        if not self._spawn_kind(held_kind):
            return False
        self._hold_used = True
        return True

    def rotate(self, axis: RotationAxis, direction: int) -> bool:
        """Rotate the active tetracube a quarter turn around a world axis.

        ``direction`` is 1 or -1. When the rotation does not fit in place,
        the configured kick offsets are tried in order. Returns whether the
        tetracube rotated.
        """
        if direction not in (-1, 1):
            raise ValueError("direction must be 1 or -1")
        if self._game_over or self._paused or self._active is None:
            return False
        was_grounded = self._is_grounded()
        rotated = _rotate_cells(
            self._active.cells,
            self._active.pivot,
            RotationAxis(axis),
            direction,
        )
        if self._fits(rotated):
            self._set_active_cells(rotated)
            self._update_grounded_lock_after_adjustment(was_grounded)
            self._emit(GameEvent(GameEventKind.ROTATE))
            return True
        for dx, dy, dz in self._kick_offsets:
            kicked = frozenset(
                (x + dx, y + dy, z + dz) for x, y, z in rotated
            )
            if self._fits(kicked):
                self._set_active_cells(kicked, (dx, dy, dz))
                self._update_grounded_lock_after_adjustment(was_grounded)
                self._emit(GameEvent(GameEventKind.ROTATE))
                return True
        return False

    def _is_grounded(self) -> bool:
        if self._active is None:
            return False
        below = frozenset(
            (x, y, z - 1) for x, y, z in self._active.cells
        )
        return not self._fits(below)

    def _effective_fall_interval_ms(self) -> float:
        interval = self._natural_fall_interval_ms()
        if self._soft_drop:
            return interval / SOFT_DROP_SPEEDUP
        return interval

    def _natural_fall_interval_ms(self) -> float:
        if self._fall_interval_ms is not None:
            return float(self._fall_interval_ms)
        return float(
            self._difficulty_curves[self._difficulty].interval_ms(self._level)
        )

    def _update_grounded_lock_after_adjustment(
        self, was_grounded: bool
    ) -> None:
        if was_grounded:
            if self._lock_resets >= MAX_LOCK_RESETS:
                if not self._is_grounded():
                    self._lock_elapsed_ms = float(GROUNDED_LOCK_MS)
                return
            self._lock_resets += 1
            self._lock_elapsed_ms = 0.0
            return
        if (
            self._is_grounded()
            and self._lock_resets < MAX_LOCK_RESETS
        ):
            self._lock_elapsed_ms = 0.0

    def _fits(self, cells: frozenset[Cell]) -> bool:
        for x, y, z in cells:
            if not (0 <= x < BOARD_WIDTH):
                return False
            if not (0 <= y < BOARD_DEPTH):
                return False
            if not (0 <= z < BOARD_HEIGHT):
                return False
            if (x, y, z) in self._locked:
                return False
        return True

    def _lock_active(self) -> None:
        if self._active is None:
            return
        for cell in self._active.cells:
            self._locked[cell] = self._active.kind
        self._active = None
        self._emit(GameEvent(GameEventKind.LOCK))
        level_before_clear = self._level
        cleared = self._clear_completed_layers()
        if cleared:
            self._score += LAYER_CLEAR_POINTS[cleared] * level_before_clear
            self._combo += 1
            self._max_combo = max(self._max_combo, self._combo)
            if self._combo >= 2:
                self._emit(
                    GameEvent(GameEventKind.COMBO, combo=self._combo)
                )
                self._combo_bonus = (
                    COMBO_BONUS_STEP
                    * (self._combo - 1)
                    * level_before_clear
                )
                self._score += self._combo_bonus
            else:
                self._combo_bonus = 0
        else:
            self._combo = 0
            self._combo_bonus = 0
        self._spawn_next_tetracube()

    @property
    def _level(self) -> int:
        return self._total_cleared_layers // 10 + 1

    def _clear_completed_layers(self) -> int:
        completed = [
            z
            for z in range(BOARD_HEIGHT)
            if all(
                (x, y, z) in self._locked
                for x in range(BOARD_WIDTH)
                for y in range(BOARD_DEPTH)
            )
        ]
        if not completed:
            return 0
        completed_set = set(completed)
        survivors: dict[Cell, TetracubeKind] = {}
        for (x, y, z), kind in self._locked.items():
            if z in completed_set:
                continue
            drop = sum(layer < z for layer in completed)
            survivors[(x, y, z - drop)] = kind
        self._locked = survivors
        self._total_cleared_layers += len(completed)
        self._emit(
            GameEvent(
                GameEventKind.LAYER_CLEAR,
                cleared_layers=tuple(completed),
            )
        )
        return len(completed)

    def _try_shift(self, dx: int, dy: int, dz: int) -> bool:
        if self._game_over or self._active is None:
            return False
        shifted = frozenset(
            (x + dx, y + dy, z + dz) for x, y, z in self._active.cells
        )
        if not self._fits(shifted):
            return False
        anchor = self._active.anchor
        pivot = self._active.pivot
        self._active = ActiveTetracube(
            kind=self._active.kind,
            anchor=(anchor[0] + dx, anchor[1] + dy, anchor[2] + dz),
            cells=shifted,
            pivot=(pivot[0] + dx, pivot[1] + dy, pivot[2] + dz),
        )
        return True

    def _fall_one_cell(self) -> bool:
        moved = self._try_shift(0, 0, -1)
        if moved and self._soft_drop:
            self._score += 1
        return moved

    def _set_active_cells(
        self,
        cells: frozenset[Cell],
        offset: Cell = (0, 0, 0),
    ) -> None:
        assert self._active is not None
        dx, dy, dz = offset
        pivot = self._active.pivot
        self._active = ActiveTetracube(
            kind=self._active.kind,
            anchor=_anchor(cells),
            cells=cells,
            pivot=(pivot[0] + dx, pivot[1] + dy, pivot[2] + dz),
        )

    def _spawn_next_tetracube(self) -> bool:
        if self._next_kind is None:
            self._next_kind = self._tetracube_source.next_kind()
        kind = self._next_kind
        if not self._spawn_kind(kind):
            return False
        self._next_kind = self._tetracube_source.next_kind()
        return True

    def _spawn_kind(self, kind: TetracubeKind) -> bool:
        anchor, cells = _spawn_cells(kind)
        if cells & self._locked.keys():
            self._active = None
            self._next_kind = None
            self._game_over = True
            self._end_reason = EndReason.TOP_OUT
            self._emit(GameEvent(GameEventKind.TOP_OUT))
            return False
        self._active = ActiveTetracube(
            kind=kind,
            anchor=anchor,
            cells=cells,
            pivot=_rotation_pivot(cells),
        )
        self._fall_elapsed_ms = 0.0
        self._lock_elapsed_ms = 0.0
        self._lock_resets = 0
        self._hold_used = False
        return True
