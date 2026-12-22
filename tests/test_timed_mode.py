from __future__ import annotations

import pytest

from tetris3d.rules.game import EndReason, GameSession, RotationAxis
from tetris3d.rules.modes import (
    GameMode,
    TIME_LIMIT_PRESETS_SECONDS,
    parse_time_limit_seconds,
)
from tetris3d.rules.shapes import TetracubeKind
from tests.helpers import FixedTetracubes, active_z


def test_timed_session_starts_with_the_configured_countdown() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=60,
        fall_interval_ms=60_000,
    )

    snapshot = session.snapshot()
    assert snapshot.mode is GameMode.TIMED
    assert snapshot.duration_seconds == 60
    assert snapshot.remaining_time_ms == 60_000
    assert snapshot.elapsed_time_ms == 0
    assert snapshot.paused is False
    assert snapshot.game_over is False


def test_default_session_is_endless_and_has_no_countdown() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
    )

    snapshot = session.snapshot()
    assert snapshot.mode is GameMode.ENDLESS
    assert snapshot.duration_seconds is None
    assert snapshot.remaining_time_ms is None
    assert snapshot.elapsed_time_ms == 0
    assert snapshot.paused is False


def test_endless_session_tracks_elapsed_time_without_a_countdown() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        fall_interval_ms=60_000,
    )

    session.tick(1_250)

    snapshot = session.snapshot()
    assert snapshot.remaining_time_ms is None
    assert snapshot.elapsed_time_ms == 1_250


def test_time_limit_presets_are_the_documented_values() -> None:
    assert TIME_LIMIT_PRESETS_SECONDS == (60, 120, 180, 300)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(10, 10), (60, 60), (300, 300), (3600, 3600)],
)
def test_timed_session_accepts_inclusive_duration_range(
    seconds: int, expected: int
) -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=seconds,
    )
    assert session.snapshot().duration_seconds == expected


def test_countdown_and_elapsed_time_advance_with_tick() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=60,
        fall_interval_ms=60_000,
    )

    session.tick(1_250)

    snapshot = session.snapshot()
    assert snapshot.remaining_time_ms == 58_750
    assert snapshot.elapsed_time_ms == 1_250
    assert snapshot.game_over is False


def test_time_up_immediately_ends_the_game_without_counting_the_active_piece() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=10,
        fall_interval_ms=60_000,
    )
    session.hard_drop()
    before = session.snapshot()
    assert before.score == 22
    assert before.active_tetracube is not None
    assert len(before.locked_cubes) == 4

    session.tick(10_000)

    snapshot = session.snapshot()
    assert snapshot.game_over is True
    assert snapshot.end_reason is EndReason.TIME_UP
    assert snapshot.active_tetracube is None
    assert snapshot.remaining_time_ms == 0
    assert snapshot.elapsed_time_ms == 10_000
    assert snapshot.locked_cubes == before.locked_cubes
    assert snapshot.score == 22
    assert snapshot.total_cleared_layers == 0

    session.tick(500)
    assert session.snapshot() == snapshot


def test_time_up_discards_a_piece_whose_lock_would_finish_after_the_deadline() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=10,
        fall_interval_ms=864,
    )

    session.tick(9_900)
    waiting = session.snapshot()
    assert waiting.active_tetracube is not None
    assert waiting.locked_cubes == frozenset()
    assert waiting.remaining_time_ms == 100
    assert waiting.game_over is False

    session.tick(100)

    snapshot = session.snapshot()
    assert snapshot.game_over is True
    assert snapshot.end_reason is EndReason.TIME_UP
    assert snapshot.active_tetracube is None
    assert snapshot.locked_cubes == frozenset()
    assert snapshot.score == 0
    assert snapshot.remaining_time_ms == 0


def test_top_out_ends_a_timed_game_before_the_countdown_expires() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=60,
        fall_interval_ms=60_000,
    )

    for _ in range(11):
        session.hard_drop()
    assert session.snapshot().game_over is False

    session.hard_drop()

    snapshot = session.snapshot()
    assert snapshot.game_over is True
    assert snapshot.end_reason is EndReason.TOP_OUT
    assert snapshot.active_tetracube is None
    assert snapshot.mode is GameMode.TIMED
    assert snapshot.duration_seconds == 60
    assert snapshot.remaining_time_ms == 60_000
    assert snapshot.elapsed_time_ms == 0


def test_pause_freezes_the_board_piece_and_timers_then_resume_continues() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=60,
        fall_interval_ms=600,
    )
    assert session.pause() is True
    paused = session.snapshot()
    assert paused.paused is True

    session.tick(5_000)
    assert session.move(1, 0) is False
    assert session.rotate(RotationAxis.Z, 1) is False
    session.hard_drop()
    assert session.hold() is False
    session.set_soft_drop(True)
    assert session.snapshot() == paused
    assert session.pause() is False

    assert session.resume() is True
    resumed = session.snapshot()
    assert resumed.paused is False
    assert resumed.remaining_time_ms == 60_000
    assert resumed.elapsed_time_ms == 0
    assert active_z(session) == 11

    session.tick(599)
    assert active_z(session) == 11
    session.tick(1)
    assert active_z(session) == 10
    assert session.snapshot().remaining_time_ms == 59_400
    assert session.snapshot().elapsed_time_ms == 600


def test_pause_freezes_a_timed_countdown_and_resume_finishes_it() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=10,
        fall_interval_ms=60_000,
    )
    session.tick(9_000)
    assert session.pause() is True
    paused = session.snapshot()

    session.tick(5_000)
    assert session.snapshot() == paused
    assert session.snapshot().remaining_time_ms == 1_000

    assert session.resume() is True
    session.tick(999)
    assert session.snapshot().remaining_time_ms == 1
    assert session.snapshot().game_over is False
    session.tick(1)

    snapshot = session.snapshot()
    assert snapshot.game_over is True
    assert snapshot.end_reason is EndReason.TIME_UP
    assert snapshot.remaining_time_ms == 0
    assert snapshot.elapsed_time_ms == 10_000


def test_toggle_pause_controls_the_same_pause_state() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=10,
    )

    assert session.toggle_pause() is True
    assert session.snapshot().paused is True
    assert session.resume() is True
    assert session.snapshot().paused is False
    assert session.pause() is True
    assert session.snapshot().paused is True
    assert session.toggle_pause() is True
    assert session.snapshot().paused is False


def test_pause_controls_are_noops_after_the_game_has_ended() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=10,
        fall_interval_ms=60_000,
    )
    session.tick(10_000)
    ended = session.snapshot()

    assert session.pause() is False
    assert session.toggle_pause() is False
    assert session.resume() is False
    assert session.snapshot() == ended


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10", 10),
        ("60", 60),
        (" 300 ", 300),
        ("+3600", 3600),
    ],
)
def test_parse_time_limit_accepts_integer_seconds_in_range(
    raw: str, expected: int
) -> None:
    assert parse_time_limit_seconds(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "9", "3601", "36000", "0", "-10", "60.5", "abc", "10_0", "300秒"],
)
def test_parse_time_limit_rejects_non_integers_and_out_of_range_values(
    raw: str,
) -> None:
    with pytest.raises(ValueError, match="10 to 3600"):
        parse_time_limit_seconds(raw)


@pytest.mark.parametrize("seconds", [0, 9, 3601, 36000, -1])
def test_timed_session_rejects_durations_outside_the_allowed_range(
    seconds: int,
) -> None:
    with pytest.raises(ValueError, match="10 to 3600"):
        GameSession(
            tetracube_source=FixedTetracubes(TetracubeKind.O),
            mode=GameMode.TIMED,
            duration_seconds=seconds,
        )


def test_timed_session_requires_a_duration_and_endless_rejects_one() -> None:
    with pytest.raises(ValueError, match="required"):
        GameSession(
            tetracube_source=FixedTetracubes(TetracubeKind.O),
            mode=GameMode.TIMED,
        )
    with pytest.raises(ValueError, match="only valid"):
        GameSession(
            tetracube_source=FixedTetracubes(TetracubeKind.O),
            mode=GameMode.ENDLESS,
            duration_seconds=60,
        )
