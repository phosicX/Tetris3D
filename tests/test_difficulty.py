from __future__ import annotations

import pytest

from tetris3d.rules.difficulty import (
    DEFAULT_DIFFICULTY_CURVES,
    Difficulty,
    FallSpeedCurve,
)
from tetris3d.rules.game import GameSession, LockedCube
from tetris3d.rules.shapes import TetracubeKind
from tests.helpers import (
    FixedTetracubes,
    active_z,
    clear_layers_with_corner_i,
    make_layer_building_session,
    make_multi_clear_session,
)


INITIAL_INTERVALS = {
    Difficulty.EASY: 1000,
    Difficulty.NORMAL: 600,
    Difficulty.HARD: 350,
}


@pytest.mark.parametrize(
    ("difficulty", "initial_ms"),
    INITIAL_INTERVALS.items(),
)
def test_default_difficulty_initial_fall_intervals(
    difficulty: Difficulty, initial_ms: int
) -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        difficulty=difficulty,
    )
    assert session.snapshot().difficulty is difficulty

    session.tick(initial_ms - 1)
    assert active_z(session) == 11
    session.tick(1)
    assert active_z(session) == 10


@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_default_curves_shorten_with_level_and_respect_the_floor(
    difficulty: Difficulty,
) -> None:
    curve = DEFAULT_DIFFICULTY_CURVES[difficulty]
    expected_initial = INITIAL_INTERVALS[difficulty]

    assert curve.interval_ms(1) == expected_initial
    assert curve.interval_ms(2) == round(expected_initial * 0.8)
    intervals = [curve.interval_ms(level) for level in range(1, 30)]
    assert all(
        later <= earlier
        for earlier, later in zip(intervals, intervals[1:], strict=False)
    )
    assert intervals[-1] == 50
    assert curve.interval_ms(100) == 50


def test_curve_parameters_and_per_difficulty_overrides_are_configurable() -> None:
    custom_easy = FallSpeedCurve(
        initial_interval_ms=400,
        minimum_interval_ms=120,
        interval_scale_per_level=0.5,
    )
    assert [custom_easy.interval_ms(level) for level in range(1, 5)] == [
        400,
        200,
        120,
        120,
    ]

    easy = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        difficulty=Difficulty.EASY,
        difficulty_curves={Difficulty.EASY: custom_easy},
    )
    easy.tick(399)
    assert active_z(easy) == 11
    easy.tick(1)
    assert active_z(easy) == 10

    normal = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        difficulty=Difficulty.NORMAL,
        difficulty_curves={Difficulty.EASY: custom_easy},
    )
    normal.tick(599)
    assert active_z(normal) == 11
    normal.tick(1)
    assert active_z(normal) == 10


def test_session_uses_the_curve_for_its_current_level() -> None:
    session = make_multi_clear_session([4, 4, 4])
    for _ in range(3):
        clear_layers_with_corner_i(session, 4)

    snapshot = session.snapshot()
    assert snapshot.total_cleared_layers == 12
    assert snapshot.level == 2
    assert snapshot.active_tetracube is not None
    assert active_z(session) == 11

    session.tick(1000)

    assert active_z(session) == 9


def test_difficulty_only_changes_the_fall_curve() -> None:
    outcomes: list[tuple[int, int, int, frozenset[LockedCube]]] = []
    for difficulty in Difficulty:
        session = make_layer_building_session(
            1,
            difficulty=difficulty,
        )
        clear_layers_with_corner_i(session, 1)

        snapshot = session.snapshot()
        outcomes.append(
            (
                snapshot.score,
                snapshot.level,
                snapshot.total_cleared_layers,
                snapshot.locked_cubes,
            )
        )

    assert outcomes[0] == outcomes[1] == outcomes[2]
