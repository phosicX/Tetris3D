from __future__ import annotations

from tetris3d.rules.game import GameSession, GameSnapshot
from tetris3d.rules.shapes import TetracubeKind


class FixedTetracubes:
    """Deterministic tetracube source for tests."""

    def __init__(self, kind: TetracubeKind) -> None:
        self._kind = kind

    def next_kind(self) -> TetracubeKind:
        return self._kind


class SequenceTetracubes:
    """Deterministic tetracube source that yields a fixed sequence."""

    def __init__(self, kinds: list[TetracubeKind]) -> None:
        self._kinds = list(kinds)

    def next_kind(self) -> TetracubeKind:
        return self._kinds.pop(0)


def make_session(
    kind: TetracubeKind = TetracubeKind.O,
    *,
    fall_interval_ms: int = 600,
) -> GameSession:
    return GameSession(
        tetracube_source=FixedTetracubes(kind),
        fall_interval_ms=fall_interval_ms,
    )


def active_cells(session: GameSession) -> frozenset[tuple[int, int, int]]:
    active = session.snapshot().active_tetracube
    assert active is not None
    return active.cells


def active_z(session: GameSession) -> int:
    active = session.snapshot().active_tetracube
    assert active is not None
    assert len(active.cells) == 4
    assert all(z == active.anchor[2] for _, _, z in active.cells)
    return active.anchor[2]


def locked_cells(session: GameSession) -> frozenset[tuple[int, int, int]]:
    snapshot: GameSnapshot = session.snapshot()
    return frozenset(cube.cell for cube in snapshot.locked_cubes)


def locked_cells_of(snapshot: GameSnapshot) -> frozenset[tuple[int, int, int]]:
    return frozenset(cube.cell for cube in snapshot.locked_cubes)
