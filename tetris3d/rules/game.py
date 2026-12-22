from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from tetris3d.rules.shapes import SHAPES, Cell, TetracubeKind
from tetris3d.rules.sources import CyclingTetracubeSource, TetracubeSource

BOARD_WIDTH = 5
BOARD_DEPTH = 5
BOARD_HEIGHT = 12
DEFAULT_FALL_INTERVAL_MS = 600


class EndReason(StrEnum):
    TOP_OUT = "top_out"


@dataclass(frozen=True)
class ActiveTetracube:
    """The 落块 currently being controlled.

    ``anchor`` is the minimum (x, y, z) cell of its current placement.
    """

    kind: TetracubeKind
    anchor: Cell
    cells: frozenset[Cell]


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
    locked_cubes: frozenset[LockedCube]
    game_over: bool
    end_reason: EndReason | None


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


class GameSession:
    """Ursina-independent rules for one game."""

    def __init__(
        self,
        *,
        tetracube_source: TetracubeSource | None = None,
        fall_interval_ms: int = DEFAULT_FALL_INTERVAL_MS,
    ) -> None:
        if fall_interval_ms <= 0:
            raise ValueError("fall_interval_ms must be positive")
        self._tetracube_source = tetracube_source or CyclingTetracubeSource()
        self._fall_interval_ms = fall_interval_ms
        self._locked: dict[Cell, TetracubeKind] = {}
        self._active: ActiveTetracube | None = None
        self._game_over = False
        self._end_reason: EndReason | None = None
        self._fall_elapsed_ms = 0
        self._spawn_next_tetracube()

    def snapshot(self) -> GameSnapshot:
        return GameSnapshot(
            board_width=BOARD_WIDTH,
            board_depth=BOARD_DEPTH,
            board_height=BOARD_HEIGHT,
            active_tetracube=self._active,
            locked_cubes=frozenset(
                LockedCube(cell=cell, kind=kind)
                for cell, kind in self._locked.items()
            ),
            game_over=self._game_over,
            end_reason=self._end_reason,
        )

    def tick(self, elapsed_ms: int) -> None:
        """Advance simulated time by ``elapsed_ms`` milliseconds."""
        if elapsed_ms < 0:
            raise ValueError("elapsed_ms must not be negative")
        if self._game_over:
            return
        self._fall_elapsed_ms += elapsed_ms
        while self._fall_elapsed_ms >= self._fall_interval_ms:
            self._fall_elapsed_ms -= self._fall_interval_ms
            if not self._try_shift(0, 0, -1):
                self._lock_active()
                if self._game_over:
                    break

    def move(self, dx: int, dy: int) -> bool:
        """Move the active tetracube one cell along x or y.

        Returns whether it moved. A blocked move leaves it unchanged.
        """
        if abs(dx) + abs(dy) != 1:
            raise ValueError("move takes exactly one unit step along x or y")
        return self._try_shift(dx, dy, 0)

    def hard_drop(self) -> None:
        """Drop the active tetracube to its lowest position and lock it."""
        if self._game_over or self._active is None:
            return
        while self._try_shift(0, 0, -1):
            pass
        self._lock_active()
        self._fall_elapsed_ms = 0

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
        self._spawn_next_tetracube()

    def _try_shift(self, dx: int, dy: int, dz: int) -> bool:
        if self._game_over or self._active is None:
            return False
        shifted = frozenset(
            (x + dx, y + dy, z + dz) for x, y, z in self._active.cells
        )
        if not self._fits(shifted):
            return False
        anchor = self._active.anchor
        self._active = ActiveTetracube(
            kind=self._active.kind,
            anchor=(anchor[0] + dx, anchor[1] + dy, anchor[2] + dz),
            cells=shifted,
        )
        return True

    def _spawn_next_tetracube(self) -> None:
        kind = self._tetracube_source.next_kind()
        anchor, cells = _spawn_cells(kind)
        if cells & self._locked.keys():
            self._active = None
            self._game_over = True
            self._end_reason = EndReason.TOP_OUT
            return
        self._active = ActiveTetracube(kind=kind, anchor=anchor, cells=cells)
