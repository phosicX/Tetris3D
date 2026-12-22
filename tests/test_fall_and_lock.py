from __future__ import annotations

from tetris3d.rules.game import (
    GameSession,
    GameSnapshot,
    RotationAxis,
)
from tests.helpers import active_z, locked_cells, make_session


def test_soft_drop_falls_twenty_times_faster_than_natural_fall() -> None:
    session = make_session()

    session.set_soft_drop(True)
    session.tick(29)
    assert active_z(session) == 11
    session.tick(1)
    assert active_z(session) == 10
    session.tick(30)
    assert active_z(session) == 9

    session.set_soft_drop(False)
    session.tick(599)
    assert active_z(session) == 9
    session.tick(1)
    assert active_z(session) == 8


def test_soft_drop_divides_the_current_natural_interval_by_twenty() -> None:
    session = make_session(fall_interval_ms=350)

    session.set_soft_drop(True)
    session.tick(17)
    assert active_z(session) == 11
    session.tick(1)
    assert active_z(session) == 10


def test_grounded_lock_waits_500ms_after_the_tetracube_lands() -> None:
    session = make_session()
    session.tick(11 * 600)
    assert active_z(session) == 0

    session.tick(499)
    assert locked_cells(session) == frozenset()
    assert active_z(session) == 0

    session.tick(1)
    assert locked_cells(session) == frozenset(
        {(1, 1, 0), (2, 1, 0), (1, 2, 0), (2, 2, 0)}
    )
    assert active_z(session) == 11


def test_grounded_lock_starts_when_the_tetracube_lands_within_a_tick() -> None:
    session = make_session()

    session.tick(11 * 600 + 499)
    assert locked_cells(session) == frozenset()

    session.tick(1)
    assert len(locked_cells(session)) == 4


def test_move_resets_the_grounded_lock_while_grounded() -> None:
    session = make_session()
    session.tick(11 * 600)
    session.tick(499)

    assert session.move(1, 0) is True
    session.tick(499)
    assert locked_cells(session) == frozenset()

    session.tick(1)
    assert len(locked_cells(session)) == 4


def test_rotation_resets_the_grounded_lock_while_grounded() -> None:
    session = make_session()
    session.tick(11 * 600)
    session.tick(499)

    assert session.rotate(RotationAxis.Z, 1) is True
    session.tick(499)
    assert locked_cells(session) == frozenset()

    session.tick(1)
    assert len(locked_cells(session)) == 4


def test_blocked_move_does_not_reset_the_grounded_lock() -> None:
    session = make_session()
    session.tick(11 * 600)
    assert session.move(-1, 0) is True
    session.tick(499)

    assert session.move(-1, 0) is False
    session.tick(1)

    assert len(locked_cells(session)) == 4


def test_grounded_lock_can_be_reset_at_most_fifteen_times_per_tetracube() -> None:
    session = make_session()
    session.tick(11 * 600)

    direction = 1
    for _ in range(15):
        session.tick(499)
        assert session.move(direction, 0) is True
        direction = -direction

    session.tick(499)
    assert session.move(direction, 0) is True
    session.tick(1)

    assert locked_cells(session) == frozenset(
        {(1, 1, 0), (2, 1, 0), (1, 2, 0), (2, 2, 0)}
    )


def test_grounded_lock_cap_still_applies_after_moving_off_a_ledge() -> None:
    session = make_session()
    assert session.move(-1, 0) is True
    session.hard_drop()
    assert session.move(-1, 0) is True
    session.tick(9 * 600)

    direction = 1
    for _ in range(15):
        session.tick(499)
        assert session.move(direction, 0) is True
        direction = -direction

    assert session.move(1, 0) is True
    session.tick(2 * 600)
    session.tick(1)

    assert len(locked_cells(session)) == 8


def test_snapshot_exposes_soft_drop_and_hold_state_without_mutating() -> None:
    session = make_session()
    snapshot: GameSnapshot = session.snapshot()

    session.set_soft_drop(True)
    session.hold()

    assert snapshot.held_kind is None
    assert snapshot.hold_used is False
