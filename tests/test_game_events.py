from __future__ import annotations

from tetris3d.rules.game import (
    EndReason,
    GameEvent,
    GameEventKind,
    GameSession,
    RotationAxis,
)
from tetris3d.rules.modes import GameMode
from tetris3d.rules.shapes import TetracubeKind
from tests.helpers import (
    FixedTetracubes,
    drop_vertical_i_at_corner,
    fill_layer_except_corner,
    make_layer_building_session,
    make_session,
    settle_naturally,
)
from tests.test_layer_clear_scoring import (
    clear_first_combo_layer,
    clear_next_combo_layer,
    make_combo_session,
    place_combo_setup,
)


def test_a_successful_rotation_emits_one_rotate_event() -> None:
    session = make_session(TetracubeKind.L)
    assert session.drain_events() == ()

    assert session.rotate(RotationAxis.Y, 1) is True

    assert session.drain_events() == (GameEvent(GameEventKind.ROTATE),)
    assert session.drain_events() == ()


def test_a_failed_rotation_emits_no_event() -> None:
    session = GameSession(tetracube_source=FixedTetracubes(TetracubeKind.I))
    session.tick(11 * 600)
    assert session.drain_events() == ()

    assert session.rotate(RotationAxis.Y, 1) is False

    assert session.drain_events() == ()


def test_hard_dropping_without_a_clear_emits_a_lock_event() -> None:
    session = make_session(TetracubeKind.O)

    session.hard_drop()

    assert session.drain_events() == (GameEvent(GameEventKind.LOCK),)


def test_clearing_a_layer_emits_lock_then_layer_clear_with_height() -> None:
    session = make_layer_building_session()
    fill_layer_except_corner(session)
    session.drain_events()

    drop_vertical_i_at_corner(session)

    assert session.drain_events() == (
        GameEvent(GameEventKind.ROTATE),
        GameEvent(GameEventKind.LOCK),
        GameEvent(GameEventKind.LAYER_CLEAR, cleared_layers=(0,)),
    )


def test_clearing_multiple_layers_reports_every_cleared_height() -> None:
    session = make_layer_building_session(2)
    for _ in range(2):
        fill_layer_except_corner(session)
    session.drain_events()

    drop_vertical_i_at_corner(session)

    assert session.drain_events() == (
        GameEvent(GameEventKind.ROTATE),
        GameEvent(GameEventKind.LOCK),
        GameEvent(GameEventKind.LAYER_CLEAR, cleared_layers=(0, 1)),
    )


def test_consecutive_clears_emit_combo_events_with_the_streak() -> None:
    session = make_combo_session()
    place_combo_setup(session)
    session.drain_events()

    clear_first_combo_layer(session)
    first = session.drain_events()
    assert first == (
        GameEvent(GameEventKind.ROTATE),
        GameEvent(GameEventKind.LOCK),
        GameEvent(GameEventKind.LAYER_CLEAR, cleared_layers=(0,)),
    )

    clear_next_combo_layer(session)
    second = session.drain_events()
    assert second == (
        GameEvent(GameEventKind.LOCK),
        GameEvent(GameEventKind.LAYER_CLEAR, cleared_layers=(0,)),
        GameEvent(GameEventKind.COMBO, combo=2),
    )

    clear_next_combo_layer(session)
    third = session.drain_events()
    assert third == (
        GameEvent(GameEventKind.LOCK),
        GameEvent(GameEventKind.LAYER_CLEAR, cleared_layers=(0,)),
        GameEvent(GameEventKind.COMBO, combo=3),
    )

    settle_naturally(session)
    assert session.drain_events() == (GameEvent(GameEventKind.LOCK),)


def test_topping_out_emits_a_top_out_event_after_the_final_lock() -> None:
    session = make_session(TetracubeKind.O)
    for _ in range(11):
        session.hard_drop()
    session.drain_events()

    session.hard_drop()

    assert session.snapshot().game_over is True
    assert session.drain_events() == (
        GameEvent(GameEventKind.LOCK),
        GameEvent(GameEventKind.TOP_OUT),
    )
    assert session.drain_events() == ()


def test_running_out_of_time_emits_a_time_up_event() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O),
        mode=GameMode.TIMED,
        duration_seconds=10,
        fall_interval_ms=100_000,
    )
    assert session.drain_events() == ()

    session.tick(9_000)
    assert session.drain_events() == ()
    session.tick(1_000)

    snapshot = session.snapshot()
    assert snapshot.game_over is True
    assert snapshot.end_reason is EndReason.TIME_UP
    assert session.drain_events() == (GameEvent(GameEventKind.TIME_UP),)
    assert session.drain_events() == ()
