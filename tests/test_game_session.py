from __future__ import annotations

import pytest

from tetris3d.rules.game import (
    EndReason,
    GameSession,
    GameSnapshot,
    LockedCube,
    RotationAxis,
)
from tetris3d.rules.shapes import TetracubeKind

O_SPAWN_CELLS = frozenset(
    {(1, 1, 11), (2, 1, 11), (1, 2, 11), (2, 2, 11)}
)
T_SPAWN_CELLS = frozenset(
    {(1, 1, 11), (2, 1, 11), (3, 1, 11), (2, 2, 11)}
)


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


def make_session() -> GameSession:
    return GameSession(tetracube_source=FixedTetracubes(TetracubeKind.O))


def test_spawns_an_o_tetracube_at_the_top_centre_of_the_board() -> None:
    snapshot = make_session().snapshot()

    assert snapshot.board_width == 5
    assert snapshot.board_depth == 5
    assert snapshot.board_height == 12
    assert snapshot.active_tetracube is not None
    assert snapshot.active_tetracube.kind is TetracubeKind.O
    assert snapshot.active_tetracube.cells == O_SPAWN_CELLS
    assert snapshot.game_over is False
    assert snapshot.end_reason is None
    assert snapshot.locked_cubes == frozenset()


def test_default_session_spawns_a_four_cube_tetracube() -> None:
    snapshot = GameSession().snapshot()

    assert snapshot.active_tetracube is not None
    assert len(snapshot.active_tetracube.cells) == 4
    assert snapshot.game_over is False


def test_snapshot_exposes_the_next_tetracube_and_advances_it_on_lock() -> None:
    source = SequenceTetracubes(
        [TetracubeKind.O, TetracubeKind.T, TetracubeKind.L]
    )
    session = GameSession(tetracube_source=source)

    assert session.snapshot().next_kind is TetracubeKind.T

    session.hard_drop()

    snapshot = session.snapshot()
    assert snapshot.active_tetracube is not None
    assert snapshot.active_tetracube.kind is TetracubeKind.T
    assert snapshot.next_kind is TetracubeKind.L


def test_hold_stores_the_active_tetracube_and_swaps_in_the_next_one() -> None:
    source = SequenceTetracubes(
        [TetracubeKind.O, TetracubeKind.T, TetracubeKind.L, TetracubeKind.I]
    )
    session = GameSession(tetracube_source=source)

    assert session.hold() is True

    snapshot = session.snapshot()
    assert snapshot.held_kind is TetracubeKind.O
    assert snapshot.hold_used is True
    assert snapshot.active_tetracube is not None
    assert snapshot.active_tetracube.kind is TetracubeKind.T
    assert snapshot.active_tetracube.cells == T_SPAWN_CELLS
    assert snapshot.next_kind is TetracubeKind.L

    assert session.hold() is False
    assert session.snapshot() == snapshot


def test_hold_swaps_the_stored_tetracube_back_at_its_spawn_position() -> None:
    source = SequenceTetracubes(
        [
            TetracubeKind.O,
            TetracubeKind.T,
            TetracubeKind.L,
            TetracubeKind.I,
        ]
    )
    session = GameSession(tetracube_source=source)
    assert session.move(1, 0) is True

    assert session.hold() is True
    session.hard_drop()
    assert session.snapshot().hold_used is False

    assert session.hold() is True

    snapshot = session.snapshot()
    assert snapshot.held_kind is TetracubeKind.L
    assert snapshot.hold_used is True
    assert snapshot.active_tetracube is not None
    assert snapshot.active_tetracube.kind is TetracubeKind.O
    assert snapshot.active_tetracube.cells == O_SPAWN_CELLS
    assert snapshot.next_kind is TetracubeKind.I


def test_hold_restores_the_stored_tetracube_initial_orientation() -> None:
    source = SequenceTetracubes(
        [
            TetracubeKind.O,
            TetracubeKind.T,
            TetracubeKind.L,
            TetracubeKind.I,
        ]
    )
    session = GameSession(tetracube_source=source)
    assert session.rotate(RotationAxis.Z, 1) is True

    assert session.hold() is True
    session.hard_drop()
    assert session.hold() is True

    active = session.snapshot().active_tetracube
    assert active is not None
    assert active.kind is TetracubeKind.O
    assert active.cells == O_SPAWN_CELLS


def test_tick_moves_the_active_tetracube_down_one_layer_per_fall_interval() -> None:
    session = make_session()

    session.tick(599)
    assert _active_z(session) == 11

    session.tick(1)
    assert _active_z(session) == 10

    session.tick(1200)
    assert _active_z(session) == 8


def test_move_shifts_the_active_tetracube_on_the_horizontal_plane_in_four_directions() -> None:
    session = make_session()

    assert session.move(1, 0) is True
    assert _active_cells(session) == frozenset(
        {(2, 1, 11), (3, 1, 11), (2, 2, 11), (3, 2, 11)}
    )

    assert session.move(0, 1) is True
    assert _active_cells(session) == frozenset(
        {(2, 2, 11), (3, 2, 11), (2, 3, 11), (3, 3, 11)}
    )

    assert session.move(-1, 0) is True
    assert session.move(0, -1) is True
    assert _active_cells(session) == O_SPAWN_CELLS


def test_move_blocked_by_a_board_wall_leaves_the_tetracube_in_place() -> None:
    expected_at_edge = {
        (1, 0): frozenset({(3, 1, 11), (4, 1, 11), (3, 2, 11), (4, 2, 11)}),
        (-1, 0): frozenset({(0, 1, 11), (1, 1, 11), (0, 2, 11), (1, 2, 11)}),
        (0, 1): frozenset({(1, 3, 11), (2, 3, 11), (1, 4, 11), (2, 4, 11)}),
        (0, -1): frozenset({(1, 0, 11), (2, 0, 11), (1, 1, 11), (2, 1, 11)}),
    }

    for direction, expected_cells in expected_at_edge.items():
        session = make_session()
        while session.move(*direction):
            pass

        assert _active_cells(session) == expected_cells
        assert session.move(*direction) is False
        assert _active_cells(session) == expected_cells


def test_hard_drop_locks_the_tetracube_on_the_floor_and_spawns_the_next_tetracube() -> None:
    session = make_session()

    session.hard_drop()

    snapshot = session.snapshot()
    assert snapshot.locked_cubes == frozenset(
        {
            LockedCube((1, 1, 0), TetracubeKind.O),
            LockedCube((2, 1, 0), TetracubeKind.O),
            LockedCube((1, 2, 0), TetracubeKind.O),
            LockedCube((2, 2, 0), TetracubeKind.O),
        }
    )
    assert snapshot.game_over is False
    assert snapshot.active_tetracube is not None
    assert snapshot.active_tetracube.kind is TetracubeKind.O
    assert snapshot.active_tetracube.cells == O_SPAWN_CELLS


def test_natural_fall_locks_the_tetracube_once_it_cannot_fall_further() -> None:
    session = make_session()

    session.tick(11 * 600)
    assert _active_z(session) == 0

    session.tick(600)

    snapshot = session.snapshot()
    assert snapshot.game_over is False
    assert snapshot.active_tetracube is not None
    assert _active_z(session) == 11
    assert _locked_cells(snapshot) == frozenset(
        {(1, 1, 0), (2, 1, 0), (1, 2, 0), (2, 2, 0)}
    )


def test_topping_out_ends_the_game_when_the_next_tetracube_cannot_spawn() -> None:
    session = make_session()

    for _ in range(11):
        session.hard_drop()
        assert session.snapshot().game_over is False

    session.hard_drop()

    game_over = session.snapshot()
    assert game_over.game_over is True
    assert game_over.end_reason is EndReason.TOP_OUT
    assert game_over.active_tetracube is None
    assert len(game_over.locked_cubes) == 12 * 4

    session.tick(600)
    assert session.move(1, 0) is False
    session.hard_drop()
    assert session.snapshot() == game_over


def test_move_blocked_by_locked_cubes_leaves_the_tetracube_in_place() -> None:
    session = make_session()

    # Left tower: x 0..1, y 1..2, z 0..2.
    for _ in range(3):
        assert session.move(-1, 0) is True
        session.hard_drop()

    # Right stack: x 3..4, y 1..2, z 0..1.
    for _ in range(2):
        assert session.move(1, 0) is True
        assert session.move(1, 0) is True
        session.hard_drop()

    assert session.move(1, 0) is True
    session.tick(9 * 600)
    resting_cells = frozenset(
        {(2, 1, 2), (2, 2, 2), (3, 1, 2), (3, 2, 2)}
    )
    assert _active_cells(session) == resting_cells

    assert session.move(-1, 0) is False
    assert _active_cells(session) == resting_cells


def test_snapshot_is_read_only_and_does_not_change_with_the_session() -> None:
    session = make_session()
    snapshot = session.snapshot()

    session.hard_drop()

    assert snapshot.locked_cubes == frozenset()
    assert snapshot.active_tetracube is not None
    assert snapshot.active_tetracube.cells == O_SPAWN_CELLS
    with pytest.raises(AttributeError):
        snapshot.game_over = True  # type: ignore[misc]
    assert snapshot.active_tetracube is not None
    with pytest.raises(AttributeError):
        snapshot.active_tetracube.anchor = (0, 0, 0)  # type: ignore[misc]


def _active_cells(session: GameSession) -> frozenset[tuple[int, int, int]]:
    active = session.snapshot().active_tetracube
    assert active is not None
    return active.cells


def _active_z(session: GameSession) -> int:
    active = session.snapshot().active_tetracube
    assert active is not None
    assert len(active.cells) == 4
    assert all(z == active.anchor[2] for _, _, z in active.cells)
    return active.anchor[2]


def _locked_cells(snapshot: GameSnapshot) -> frozenset[tuple[int, int, int]]:
    return frozenset(cube.cell for cube in snapshot.locked_cubes)
