from __future__ import annotations

import pytest

from tetris3d.rules.game import GameSession, LockedCube
from tetris3d.rules.shapes import TetracubeKind
from tests.helpers import (
    SequenceTetracubes,
    clear_layers_with_corner_i,
    drop_vertical_i_at_corner,
    fill_layer_except_corner,
    fill_layer_except_corner_and_origin,
    locked_cells,
    make_layer_building_session,
    make_multi_clear_session,
    move_active_to,
    settle_naturally,
)


COMBO_KINDS: list[TetracubeKind] = (
    [TetracubeKind.O] * 4
    + [TetracubeKind.I] * 2
    + ([TetracubeKind.O] * 3 + [TetracubeKind.I] * 2) * 2
    + [TetracubeKind.I, TetracubeKind.O, TetracubeKind.O]
    + [TetracubeKind.O] * 4
)


def make_combo_session(*, prefill_four_layer_clears: int = 0) -> GameSession:
    kinds: list[TetracubeKind] = []
    for _ in range(prefill_four_layer_clears):
        kinds.extend(
            ([TetracubeKind.O] * 4 + [TetracubeKind.I] * 2) * 4
            + [TetracubeKind.I]
        )
    kinds.extend(COMBO_KINDS)
    return GameSession(tetracube_source=SequenceTetracubes(kinds))


def place_combo_setup(session: GameSession) -> None:
    fill_layer_except_corner(session)
    fill_layer_except_corner_and_origin(session)
    fill_layer_except_corner_and_origin(session)


def clear_first_combo_layer(session: GameSession) -> None:
    drop_vertical_i_at_corner(session)


def clear_next_combo_layer(session: GameSession) -> None:
    move_active_to(session, 0, 0)
    settle_naturally(session)


def test_complete_layer_clears_and_cells_above_drop_down() -> None:
    session = make_layer_building_session()
    fill_layer_except_corner(session)
    assert len(locked_cells(session)) == 24

    drop_vertical_i_at_corner(session)

    snapshot = session.snapshot()
    assert snapshot.score == 100
    assert snapshot.total_cleared_layers == 1
    assert snapshot.locked_cubes == frozenset(
        {
            LockedCube((4, 4, 0), TetracubeKind.I),
            LockedCube((4, 4, 1), TetracubeKind.I),
            LockedCube((4, 4, 2), TetracubeKind.I),
        }
    )


def test_multiple_complete_layers_clear_together_and_upper_cells_fall_further() -> None:
    session = make_layer_building_session(2)
    for _ in range(2):
        fill_layer_except_corner(session)
    assert len(locked_cells(session)) == 48

    drop_vertical_i_at_corner(session)

    snapshot = session.snapshot()
    assert snapshot.total_cleared_layers == 2
    assert snapshot.locked_cubes == frozenset(
        {
            LockedCube((4, 4, 0), TetracubeKind.I),
            LockedCube((4, 4, 1), TetracubeKind.I),
        }
    )


@pytest.mark.parametrize(
    ("layer_count", "expected_score"),
    [(1, 100), (2, 300), (3, 500), (4, 800)],
)
def test_layer_clear_score_table_matches_one_to_four_layers(
    layer_count: int, expected_score: int
) -> None:
    session = make_layer_building_session(layer_count)
    for _ in range(layer_count):
        fill_layer_except_corner(session)

    drop_vertical_i_at_corner(session)

    snapshot = session.snapshot()
    assert snapshot.total_cleared_layers == layer_count
    assert snapshot.score == expected_score
    assert snapshot.level == 1


def test_level_is_total_cleared_layers_divided_by_ten_plus_one() -> None:
    session = make_multi_clear_session([4, 4, 2, 4, 4, 4, 4, 4])

    cleared = 0
    for layers, expected_level in ((4, 1), (4, 1), (2, 2)):
        clear_layers_with_corner_i(session, layers)
        cleared += layers
        snapshot = session.snapshot()
        assert snapshot.total_cleared_layers == cleared
        assert snapshot.level == expected_level

    later = make_multi_clear_session([4, 4, 4, 4, 4])
    for cleared in range(4, 21, 4):
        clear_layers_with_corner_i(later, 4)
        snapshot = later.snapshot()
        assert snapshot.total_cleared_layers == cleared
        assert snapshot.level == cleared // 10 + 1


def test_multi_layer_score_uses_level_before_clearing() -> None:
    session = make_multi_clear_session([4, 4, 2])

    clear_layers_with_corner_i(session, 4)
    clear_layers_with_corner_i(session, 4)
    assert session.snapshot().score == 1600
    assert session.snapshot().level == 1

    clear_layers_with_corner_i(session, 2)

    snapshot = session.snapshot()
    assert snapshot.total_cleared_layers == 10
    assert snapshot.level == 2
    assert snapshot.score == 1900


def test_level_two_layer_score_uses_the_new_level_after_reaching_it() -> None:
    session = make_multi_clear_session([4, 4, 4, 1])

    for _ in range(3):
        clear_layers_with_corner_i(session, 4)
    assert session.snapshot().score == 2400
    assert session.snapshot().level == 2

    clear_layers_with_corner_i(session, 1)

    snapshot = session.snapshot()
    assert snapshot.total_cleared_layers == 13
    assert snapshot.level == 2
    assert snapshot.score == 2600


def test_consecutive_clearing_locks_build_combo_and_a_non_clearing_lock_breaks_it() -> None:
    session = make_combo_session()
    place_combo_setup(session)

    clear_first_combo_layer(session)
    first = session.snapshot()
    assert first.total_cleared_layers == 1
    assert first.combo == 1
    assert first.combo_bonus == 0
    assert first.score == 100

    clear_next_combo_layer(session)
    second = session.snapshot()
    assert second.total_cleared_layers == 2
    assert second.combo == 2
    assert second.combo_bonus == 50
    assert second.score == 250

    clear_next_combo_layer(session)
    third = session.snapshot()
    assert third.total_cleared_layers == 3
    assert third.combo == 3
    assert third.combo_bonus == 100
    assert third.score == 450

    settle_naturally(session)
    interrupted = session.snapshot()
    assert interrupted.total_cleared_layers == 3
    assert interrupted.combo == 0
    assert interrupted.combo_bonus == 0
    assert interrupted.score == 450


def test_snapshot_keeps_highest_combo_after_the_combo_is_broken() -> None:
    session = make_combo_session()
    assert session.snapshot().max_combo == 0
    place_combo_setup(session)

    clear_first_combo_layer(session)
    assert session.snapshot().combo == 1
    assert session.snapshot().max_combo == 1

    clear_next_combo_layer(session)
    assert session.snapshot().combo == 2
    assert session.snapshot().max_combo == 2

    clear_next_combo_layer(session)
    assert session.snapshot().combo == 3
    assert session.snapshot().max_combo == 3

    settle_naturally(session)
    snapshot = session.snapshot()
    assert snapshot.combo == 0
    assert snapshot.max_combo == 3


def test_combo_bonus_uses_level_before_each_clear() -> None:
    session = make_combo_session(prefill_four_layer_clears=3)
    for _ in range(3):
        clear_layers_with_corner_i(session, 4)
    assert session.snapshot().level == 2
    assert session.snapshot().score == 2400

    place_combo_setup(session)
    clear_first_combo_layer(session)
    assert session.snapshot().score == 2600

    clear_next_combo_layer(session)
    assert session.snapshot().combo_bonus == 100
    assert session.snapshot().score == 2900

    clear_next_combo_layer(session)
    snapshot = session.snapshot()
    assert snapshot.total_cleared_layers == 15
    assert snapshot.level == 2
    assert snapshot.combo == 3
    assert snapshot.combo_bonus == 200
    assert snapshot.score == 3300
