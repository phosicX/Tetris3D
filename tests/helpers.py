from __future__ import annotations

from collections.abc import Mapping

from tetris3d.rules.difficulty import Difficulty, FallSpeedCurve
from tetris3d.rules.game import GameSession, GameSnapshot, RotationAxis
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
    fall_interval_ms: int | None = None,
    difficulty: Difficulty = Difficulty.NORMAL,
    difficulty_curves: Mapping[Difficulty, FallSpeedCurve] | None = None,
) -> GameSession:
    return GameSession(
        tetracube_source=FixedTetracubes(kind),
        fall_interval_ms=fall_interval_ms,
        difficulty=difficulty,
        difficulty_curves=difficulty_curves,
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


def move_active_to(session: GameSession, x: int, y: int) -> None:
    """Move the active tetracube to the given horizontal anchor."""
    active = session.snapshot().active_tetracube
    assert active is not None
    dx = x - active.anchor[0]
    dy = y - active.anchor[1]
    while dx:
        step = 1 if dx > 0 else -1
        assert session.move(step, 0)
        dx -= step
    while dy:
        step = 1 if dy > 0 else -1
        assert session.move(0, step)
        dy -= step


def settle_naturally(session: GameSession, *, step_ms: int = 20) -> None:
    """Advance time until the active tetracube locks without drop points."""
    def locked_cell_total(snapshot: GameSnapshot) -> int:
        return len(snapshot.locked_cubes) + 25 * snapshot.total_cleared_layers

    snapshot = session.snapshot()
    locked_cell_count = locked_cell_total(snapshot)
    for _ in range(2000):
        session.tick(step_ms)
        snapshot = session.snapshot()
        new_locked_cell_count = locked_cell_total(snapshot)
        if snapshot.game_over or new_locked_cell_count != locked_cell_count:
            return
    raise AssertionError("active tetracube did not lock in time")


def fill_layer_except_corner(session: GameSession) -> None:
    """Fill every cell of the bottom layer except (4, 4)."""
    for x, y in ((0, 0), (2, 0), (0, 2), (2, 2)):
        move_active_to(session, x, y)
        settle_naturally(session)

    assert session.rotate(RotationAxis.Z, 1)
    move_active_to(session, 4, 0)
    settle_naturally(session)

    move_active_to(session, 0, 4)
    settle_naturally(session)


def fill_layer_except_corner_and_origin(session: GameSession) -> None:
    """Fill 20 cells, leaving a 2x2 origin hole and the corner hole."""
    for x, y in ((2, 0), (0, 2), (2, 2)):
        move_active_to(session, x, y)
        settle_naturally(session)

    assert session.rotate(RotationAxis.Z, 1)
    move_active_to(session, 4, 0)
    settle_naturally(session)

    move_active_to(session, 0, 4)
    settle_naturally(session)


def drop_vertical_i_at_corner(session: GameSession) -> None:
    assert session.rotate(RotationAxis.Y, 1)
    move_active_to(session, 4, 4)
    settle_naturally(session)


def _layer_fill_kinds(layer_count: int) -> list[TetracubeKind]:
    return (
        [TetracubeKind.O] * 4 + [TetracubeKind.I] * 2
    ) * layer_count


def make_layer_building_session(
    layer_count: int = 1,
    *,
    difficulty: Difficulty = Difficulty.NORMAL,
    difficulty_curves: Mapping[Difficulty, FallSpeedCurve] | None = None,
) -> GameSession:
    kinds = (
        _layer_fill_kinds(layer_count)
        + [TetracubeKind.I]
        + [TetracubeKind.O] * 4
    )
    return GameSession(
        tetracube_source=SequenceTetracubes(kinds),
        difficulty=difficulty,
        difficulty_curves=difficulty_curves,
    )


def make_multi_clear_session(layer_counts: list[int]) -> GameSession:
    kinds: list[TetracubeKind] = []
    for layer_count in layer_counts:
        kinds.extend(_layer_fill_kinds(layer_count))
        kinds.append(TetracubeKind.I)
    kinds.extend([TetracubeKind.O] * 4)
    return GameSession(tetracube_source=SequenceTetracubes(kinds))


def clear_layers_with_corner_i(
    session: GameSession, layer_count: int
) -> None:
    for _ in range(layer_count):
        fill_layer_except_corner(session)
    drop_vertical_i_at_corner(session)
