from __future__ import annotations

from tetris3d.rules.game import GameSession, RotationAxis
from tetris3d.rules.modes import GameMode
from tetris3d.rules.shapes import TetracubeKind
from tests.helpers import FixedTetracubes, make_session


def ghost_cells(session: GameSession) -> frozenset[tuple[int, int, int]]:
    ghost = session.snapshot().ghost_tetracube
    assert ghost is not None
    return ghost.cells


def test_spawned_o_projects_to_the_floor_with_the_same_shape() -> None:
    snapshot = make_session(TetracubeKind.O).snapshot()

    ghost = snapshot.ghost_tetracube
    assert ghost is not None
    assert ghost.kind is TetracubeKind.O
    assert ghost.cells == frozenset(
        {(1, 1, 0), (2, 1, 0), (1, 2, 0), (2, 2, 0)}
    )
    assert ghost.anchor == (1, 1, 0)


def test_ghost_follows_horizontal_moves() -> None:
    session = make_session(TetracubeKind.O)

    assert session.move(-1, 0) is True

    assert ghost_cells(session) == frozenset(
        {(0, 1, 0), (1, 1, 0), (0, 2, 0), (1, 2, 0)}
    )


def test_ghost_reflects_a_rotated_shape() -> None:
    session = GameSession(tetracube_source=FixedTetracubes(TetracubeKind.L))
    session.tick(5 * 600)

    assert session.rotate(RotationAxis.Y, 1) is True

    snapshot = session.snapshot()
    assert snapshot.active_tetracube is not None
    assert snapshot.active_tetracube.cells == frozenset(
        {(2, 1, 6), (2, 1, 5), (2, 1, 4), (2, 2, 6)}
    )
    ghost = snapshot.ghost_tetracube
    assert ghost is not None
    assert ghost.kind is TetracubeKind.L
    assert ghost.cells == frozenset(
        {(2, 1, 2), (2, 1, 1), (2, 1, 0), (2, 2, 2)}
    )
    assert ghost.anchor == (2, 1, 0)


def test_ghost_stops_on_locked_cubes_and_drops_after_moving_away() -> None:
    session = make_session(TetracubeKind.O)
    session.hard_drop()

    snapshot = session.snapshot()
    assert snapshot.active_tetracube is not None
    ghost = snapshot.ghost_tetracube
    assert ghost is not None
    assert ghost.cells == frozenset(
        {(1, 1, 1), (2, 1, 1), (1, 2, 1), (2, 2, 1)}
    )

    assert session.move(1, 0) is True
    assert session.move(1, 0) is True

    assert ghost_cells(session) == frozenset(
        {(3, 1, 0), (4, 1, 0), (3, 2, 0), (4, 2, 0)}
    )


def test_ghost_coincides_with_the_grounded_active_tetracube() -> None:
    session = make_session(TetracubeKind.O)
    session.tick(11 * 600)

    snapshot = session.snapshot()
    assert snapshot.active_tetracube is not None
    assert snapshot.active_tetracube.anchor[2] == 0
    assert snapshot.ghost_tetracube == snapshot.active_tetracube


def test_ghost_is_absent_when_the_game_is_over() -> None:
    session = make_session(TetracubeKind.O)
    for _ in range(12):
        session.hard_drop()

    snapshot = session.snapshot()
    assert snapshot.game_over is True
    assert snapshot.ghost_tetracube is None


def test_ghost_is_absent_after_time_up() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=10,
        fall_interval_ms=100_000,
    )
    session.tick(10_000)

    snapshot = session.snapshot()
    assert snapshot.game_over is True
    assert snapshot.ghost_tetracube is None
