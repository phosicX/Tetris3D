from __future__ import annotations

from tests.helpers import active_z, make_session


def test_soft_drop_scores_one_point_per_cell_descended() -> None:
    session = make_session()
    session.set_soft_drop(True)

    session.tick(30)
    assert active_z(session) == 10
    assert session.snapshot().score == 1

    session.tick(90)
    assert active_z(session) == 7
    assert session.snapshot().score == 4

    session.set_soft_drop(False)
    session.tick(600)
    assert active_z(session) == 6
    assert session.snapshot().score == 4


def test_hard_drop_scores_two_points_per_cell_descended() -> None:
    session = make_session()

    session.hard_drop()
    assert session.snapshot().score == 22

    session.hard_drop()
    assert session.snapshot().score == 42


def test_hard_drop_after_soft_drop_does_not_score_soft_drop_cells_twice() -> None:
    session = make_session()
    session.set_soft_drop(True)
    session.tick(30)
    assert session.snapshot().score == 1

    session.hard_drop()

    assert session.snapshot().score == 21
