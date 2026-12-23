from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from tetris3d.rules.difficulty import Difficulty
from tetris3d.rules.game import GameSession
from tetris3d.rules.modes import GameMode
from tetris3d.rules.save import (
    ALL_COMBINATIONS,
    DEFAULT_KEY_BINDINGS,
    DEFAULT_SETTINGS,
    TOP_SCORES_PER_COMBINATION,
    GameRecord,
    KeyBindingConflictError,
    SaveError,
    SaveValidationError,
    SaveStore,
    UnsupportedSaveVersionError,
    default_save_path,
)
from tetris3d.rules.shapes import TetracubeKind
from tests.helpers import FixedTetracubes


def fixed_clock() -> datetime:
    return datetime(
        2026, 12, 22, 20, 30, 15, tzinfo=timezone(timedelta(hours=8))
    )


def record(
    score: int,
    *,
    mode: GameMode = GameMode.ENDLESS,
    difficulty: Difficulty = Difficulty.NORMAL,
    cleared_layers: int = 0,
    survival_time_ms: int = 0,
    max_combo: int = 0,
) -> GameRecord:
    return GameRecord(
        mode=mode,
        difficulty=difficulty,
        score=score,
        cleared_layers=cleared_layers,
        survival_time_ms=survival_time_ms,
        max_combo=max_combo,
    )


def test_missing_save_file_yields_default_store(tmp_path: Path) -> None:
    path = tmp_path / "saves" / "save.json"

    store = SaveStore(path)

    assert store.settings == dict(DEFAULT_SETTINGS)
    assert store.key_bindings == dict(DEFAULT_KEY_BINDINGS)
    for mode, difficulty in ALL_COMBINATIONS:
        assert store.leaderboard(mode, difficulty) == ()
        best = store.best_for(mode, difficulty)
        assert best.high_score == 0
        assert best.max_combo == 0
    stats = store.stats
    assert stats.total_games == 0
    assert stats.total_cleared_layers == 0
    assert stats.longest_survival_ms == 0
    assert stats.max_combo == 0
    assert not path.exists()


def test_default_save_path_is_a_versioned_file_under_appdata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))

    assert default_save_path() == tmp_path / "Tetris3D" / "save.json"

    store = SaveStore()
    store.update_settings({"show_timer": False})

    save_file = tmp_path / "Tetris3D" / "save.json"
    assert save_file.exists()
    assert SaveStore().settings["show_timer"] is False


def test_record_game_keeps_the_top_five_sorted_with_full_entry_details(
    tmp_path: Path,
) -> None:
    path = tmp_path / "save.json"
    store = SaveStore(path, clock=fixed_clock)
    results = [
        (120, 1, 10_000, 1),
        (900, 6, 90_000, 4),
        (450, 3, 45_000, 2),
        (900, 7, 100_000, 5),
        (300, 2, 20_000, 1),
        (700, 5, 70_000, 3),
        (50, 0, 5_000, 0),
        (800, 4, 80_000, 2),
    ]
    ranks: list[int | None] = []
    for score, layers, survival, max_combo in results:
        ranks.append(
            store.record_game(
                record(
                    score,
                    cleared_layers=layers,
                    survival_time_ms=survival,
                    max_combo=max_combo,
                )
            )
        )

    board = store.leaderboard(GameMode.ENDLESS, Difficulty.NORMAL)
    assert len(board) == TOP_SCORES_PER_COMBINATION == 5
    assert [entry.score for entry in board] == [900, 900, 800, 700, 450]
    # Equal scores keep the earlier entry ahead of the later one.
    assert board[0].cleared_layers == 6
    assert board[1].cleared_layers == 7
    assert board[0].survival_time_ms == 90_000
    assert board[0].date == "2026-12-22T20:30:15+08:00"
    assert board[2].cleared_layers == 4
    assert board[2].survival_time_ms == 80_000

    assert ranks[0] == 1
    assert ranks[6] is None
    assert ranks[-1] == 3
    for mode, difficulty in ALL_COMBINATIONS:
        if (mode, difficulty) != (GameMode.ENDLESS, Difficulty.NORMAL):
            assert store.leaderboard(mode, difficulty) == ()

    reloaded = SaveStore(path)
    assert reloaded.leaderboard(GameMode.ENDLESS, Difficulty.NORMAL) == board


def test_stats_accumulate_globally_and_per_combination(tmp_path: Path) -> None:
    path = tmp_path / "save.json"
    moments = iter(
        datetime(2026, 12, 22, 20, minute, tzinfo=timezone(timedelta(hours=8)))
        for minute in range(4)
    )
    store = SaveStore(path, clock=lambda: next(moments))

    store.record_game(
        record(
            120,
            mode=GameMode.TIMED,
            difficulty=Difficulty.HARD,
            cleared_layers=2,
            survival_time_ms=50_000,
            max_combo=3,
        )
    )
    store.record_game(
        record(
            400,
            mode=GameMode.TIMED,
            difficulty=Difficulty.HARD,
            cleared_layers=4,
            survival_time_ms=30_000,
            max_combo=1,
        )
    )
    store.record_game(
        record(
            50,
            mode=GameMode.ENDLESS,
            difficulty=Difficulty.EASY,
            cleared_layers=0,
            survival_time_ms=120_000,
            max_combo=0,
        )
    )
    store.record_game(
        record(
            75,
            mode=GameMode.ENDLESS,
            difficulty=Difficulty.EASY,
            cleared_layers=1,
            survival_time_ms=60_000,
            max_combo=2,
        )
    )

    stats = store.stats
    assert stats.total_games == 4
    assert stats.total_cleared_layers == 7
    assert stats.longest_survival_ms == 120_000
    assert stats.max_combo == 3
    timed_hard = store.best_for(GameMode.TIMED, Difficulty.HARD)
    assert (timed_hard.high_score, timed_hard.max_combo) == (400, 3)
    endless_easy = store.best_for(GameMode.ENDLESS, Difficulty.EASY)
    assert (endless_easy.high_score, endless_easy.max_combo) == (75, 2)
    untouched = store.best_for(GameMode.ENDLESS, Difficulty.NORMAL)
    assert (untouched.high_score, untouched.max_combo) == (0, 0)
    assert [entry.date for entry in store.leaderboard(
        GameMode.TIMED, Difficulty.HARD
    )] == [
        "2026-12-22T20:01:00+08:00",
        "2026-12-22T20:00:00+08:00",
    ]

    assert SaveStore(path).stats == stats


def test_game_record_from_finished_session_snapshot_is_saved(
    tmp_path: Path,
) -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.O)
    )
    for _ in range(12):
        session.hard_drop()
    snapshot = session.snapshot()
    assert snapshot.game_over is True

    store = SaveStore(tmp_path / "save.json", clock=fixed_clock)
    store.record_game(GameRecord.from_snapshot(snapshot))

    board = store.leaderboard(snapshot.mode, snapshot.difficulty)
    assert len(board) == 1
    assert board[0].score == snapshot.score
    assert board[0].cleared_layers == snapshot.total_cleared_layers
    assert board[0].survival_time_ms == snapshot.elapsed_time_ms
    assert board[0].date == "2026-12-22T20:30:15+08:00"
    stats = store.stats
    assert stats.total_games == 1
    assert stats.total_cleared_layers == snapshot.total_cleared_layers
    assert stats.longest_survival_ms == snapshot.elapsed_time_ms
    assert stats.max_combo == snapshot.max_combo


@pytest.mark.parametrize(
    "text",
    [
        "",
        "{not json",
        "null",
        "[]",
        '{"version": 999}',
        '{"version": 1, "settings": {}}',
        '{"version": true}',
    ],
)
def test_corrupt_save_files_fall_back_to_defaults(
    tmp_path: Path, text: str
) -> None:
    path = tmp_path / "save.json"
    path.write_text(text, encoding="utf-8")

    store = SaveStore(path)

    assert store.settings == dict(DEFAULT_SETTINGS)
    assert store.key_bindings == dict(DEFAULT_KEY_BINDINGS)
    assert store.stats.total_games == 0
    assert store.leaderboard(GameMode.ENDLESS, Difficulty.NORMAL) == ()


def test_undecodable_save_file_falls_back_to_defaults(
    tmp_path: Path,
) -> None:
    path = tmp_path / "save.json"
    path.write_bytes(b"\xff\xfe\x00not utf-8")

    store = SaveStore(path)

    assert store.settings == dict(DEFAULT_SETTINGS)
    assert store.stats.total_games == 0


def test_a_store_with_defaults_can_overwrite_a_corrupt_save(
    tmp_path: Path,
) -> None:
    path = tmp_path / "save.json"
    path.write_text("{broken", encoding="utf-8")
    store = SaveStore(path)

    store.update_settings({"show_timer": False})

    assert json.loads(path.read_text(encoding="utf-8"))["version"] == 1
    assert SaveStore(path).settings["show_timer"] is False


def test_settings_and_key_bindings_round_trip_through_one_json_file(
    tmp_path: Path,
) -> None:
    path = tmp_path / "save.json"
    store = SaveStore(path)

    store.update_settings(
        {
            "ghost_piece": False,
            "next_preview": False,
            "show_timer": False,
            "mouse_sensitivity": 2.5,
            "sound_enabled": False,
            "master_volume": 0.25,
            "fullscreen": True,
            "horizontal_view_direction": "drag_scene",
        }
    )
    store.update_key_bindings({"pause": "escape", "move_left": "j"})
    store.save()

    assert [entry.name for entry in path.parent.iterdir()] == ["save.json"]
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["version"] == 1

    loaded = SaveStore(path)
    assert loaded.settings == {
        "ghost_piece": False,
        "next_preview": False,
        "show_timer": False,
        "mouse_sensitivity": 2.5,
        "sound_enabled": False,
        "master_volume": 0.25,
        "fullscreen": True,
        "horizontal_view_direction": "drag_scene",
    }
    assert loaded.key_bindings == {
        **DEFAULT_KEY_BINDINGS,
        "pause": "escape",
        "move_left": "j",
    }
    returned_settings = loaded.settings
    returned_settings["ghost_piece"] = True
    assert loaded.settings["ghost_piece"] is False

    loaded.update_settings({"show_timer": True})
    store.load()
    assert store.settings["show_timer"] is True


@pytest.mark.parametrize(
    "change",
    [
        {"unknown_setting": True},
        {"ghost_piece": 1},
        {"show_timer": "yes"},
        {"mouse_sensitivity": 99.0},
        {"mouse_sensitivity": 0.0},
        {"mouse_sensitivity": float("nan")},
        {"master_volume": -0.1},
        {"master_volume": 1.5},
        {"horizontal_view_direction": "sideways"},
        {"horizontal_view_direction": None},
        {"horizontal_view_direction": 1},
    ],
)
def test_invalid_settings_are_rejected_without_touching_the_save(
    tmp_path: Path, change: dict[str, object]
) -> None:
    path = tmp_path / "save.json"
    store = SaveStore(path)
    store.record_game(record(100))
    before = path.read_bytes()

    with pytest.raises(SaveValidationError):
        store.update_settings(change)

    assert store.settings == dict(DEFAULT_SETTINGS)
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "change",
    [
        {"jump": "x"},
        {"pause": ""},
        {"pause": "   "},
        {"pause": 5},
        {"pause": "not-a-key"},
        {"move_left": "escape"},
    ],
)
def test_invalid_key_bindings_are_rejected_without_touching_the_save(
    tmp_path: Path, change: dict[str, object]
) -> None:
    path = tmp_path / "save.json"
    store = SaveStore(path)

    with pytest.raises(SaveValidationError):
        store.update_key_bindings(change)  # type: ignore[arg-type]

    assert store.key_bindings == dict(DEFAULT_KEY_BINDINGS)
    assert not path.exists()


def test_conflicting_key_bindings_are_rejected_without_touching_the_save(
    tmp_path: Path,
) -> None:
    path = tmp_path / "save.json"
    store = SaveStore(path)
    store.update_key_bindings({"move_left": "j"})
    before = path.read_bytes()
    before_bindings = store.key_bindings

    with pytest.raises(KeyBindingConflictError) as raised:
        store.update_key_bindings({"move_right": "j"})

    assert store.key_bindings == before_bindings
    assert path.read_bytes() == before
    assert raised.value.key == "j"
    assert {raised.value.first_action, raised.value.second_action} == {
        "move_left",
        "move_right",
    }
    assert "冲突" in str(raised.value)


def test_conflicting_key_bindings_in_a_save_file_fall_back_without_losing_other_data(
    tmp_path: Path,
) -> None:
    path = tmp_path / "save.json"
    store = SaveStore(path)
    store.record_game(record(100))
    store.update_settings({"show_timer": False})
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["key_bindings"]["move_right"] = payload["key_bindings"]["move_left"]
    path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = SaveStore(path)

    assert loaded.settings["show_timer"] is False
    assert loaded.key_bindings == dict(DEFAULT_KEY_BINDINGS)
    assert loaded.stats.total_games == 1
    assert loaded.leaderboard(GameMode.ENDLESS, Difficulty.NORMAL)[0].score == 100


def test_invalid_key_name_in_a_save_file_falls_back_without_losing_other_data(
    tmp_path: Path,
) -> None:
    path = tmp_path / "save.json"
    store = SaveStore(path)
    store.record_game(record(100))
    store.update_settings({"show_timer": False})
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["key_bindings"]["pause"] = "not-a-key"
    path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = SaveStore(path)

    assert loaded.settings["show_timer"] is False
    assert loaded.key_bindings == dict(DEFAULT_KEY_BINDINGS)
    assert loaded.stats.total_games == 1
    assert loaded.leaderboard(GameMode.ENDLESS, Difficulty.NORMAL)[0].score == 100


@pytest.mark.parametrize(
    ("setting", "invalid_value"),
    [
        ("mouse_sensitivity", 99.0),
        ("mouse_sensitivity", 0.0),
        ("master_volume", -0.1),
        ("master_volume", 1.5),
        ("show_timer", "yes"),
        ("ghost_piece", 1),
        ("horizontal_view_direction", "sideways"),
        ("horizontal_view_direction", None),
    ],
)
def test_invalid_settings_in_a_save_file_fall_back_without_losing_other_data(
    tmp_path: Path,
    setting: str,
    invalid_value: object,
) -> None:
    path = tmp_path / "save.json"
    store = SaveStore(path)
    store.record_game(record(100))
    store.update_key_bindings({"move_left": "j"})
    store.update_settings({"show_timer": False})
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["settings"][setting] = invalid_value
    path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = SaveStore(path)

    assert loaded.settings == dict(DEFAULT_SETTINGS)
    assert loaded.key_bindings == {
        **DEFAULT_KEY_BINDINGS,
        "move_left": "j",
    }
    assert loaded.stats.total_games == 1
    assert loaded.leaderboard(GameMode.ENDLESS, Difficulty.NORMAL)[0].score == 100


def test_old_save_without_horizontal_view_direction_defaults_to_follow_mouse(
    tmp_path: Path,
) -> None:
    path = tmp_path / "save.json"
    store = _populated_store(path)
    saved_stats = store.stats
    saved_board = store.leaderboard(GameMode.TIMED, Difficulty.HARD)
    payload = json.loads(path.read_text(encoding="utf-8"))
    del payload["settings"]["horizontal_view_direction"]
    path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = SaveStore(path)

    assert loaded.settings == {
        **dict(DEFAULT_SETTINGS),
        "show_timer": False,
        "mouse_sensitivity": 1.5,
        "horizontal_view_direction": "follow_mouse",
    }
    assert loaded.key_bindings == {
        **DEFAULT_KEY_BINDINGS,
        "pause": "escape",
    }
    assert loaded.stats == saved_stats
    assert loaded.leaderboard(GameMode.TIMED, Difficulty.HARD) == saved_board


def test_old_export_without_horizontal_view_direction_imports_with_default(
    tmp_path: Path,
) -> None:
    source = _populated_store(tmp_path / "source" / "save.json")
    exported = tmp_path / "old-export.json"
    source.export_to(exported)
    saved_settings = source.settings
    saved_bindings = source.key_bindings
    saved_board = source.leaderboard(GameMode.TIMED, Difficulty.HARD)
    saved_stats = source.stats
    payload = json.loads(exported.read_text(encoding="utf-8"))
    del payload["settings"]["horizontal_view_direction"]
    exported.write_text(json.dumps(payload), encoding="utf-8")

    target = SaveStore(tmp_path / "target" / "save.json")
    target.import_from(exported)

    assert target.settings == {
        **saved_settings,
        "horizontal_view_direction": "follow_mouse",
    }
    assert target.key_bindings == saved_bindings
    assert target.leaderboard(GameMode.TIMED, Difficulty.HARD) == saved_board
    assert target.stats == saved_stats


def test_unknown_setting_in_a_save_file_falls_back_without_losing_other_data(
    tmp_path: Path,
) -> None:
    path = tmp_path / "save.json"
    store = SaveStore(path)
    store.record_game(record(100))
    store.update_key_bindings({"move_left": "j"})
    store.update_settings({"show_timer": False})
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["settings"]["unknown_setting"] = True
    path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = SaveStore(path)

    assert loaded.settings == dict(DEFAULT_SETTINGS)
    assert loaded.key_bindings == {
        **DEFAULT_KEY_BINDINGS,
        "move_left": "j",
    }
    assert loaded.stats.total_games == 1
    assert loaded.leaderboard(GameMode.ENDLESS, Difficulty.NORMAL)[0].score == 100


def test_every_action_can_be_rebound_and_persists(tmp_path: Path) -> None:
    path = tmp_path / "save.json"
    store = SaveStore(path)
    custom_bindings = {
        action: chr(ord("a") + index)
        for index, action in enumerate(DEFAULT_KEY_BINDINGS)
    }

    store.update_key_bindings(custom_bindings)

    assert SaveStore(path).key_bindings == custom_bindings


def _populated_store(path: Path) -> SaveStore:
    store = SaveStore(path, clock=fixed_clock)
    store.record_game(
        record(
            320,
            mode=GameMode.TIMED,
            difficulty=Difficulty.HARD,
            cleared_layers=3,
            survival_time_ms=60_000,
            max_combo=2,
        )
    )
    store.record_game(
        record(
            120,
            cleared_layers=1,
            survival_time_ms=30_000,
            max_combo=1,
        )
    )
    store.update_settings({"show_timer": False, "mouse_sensitivity": 1.5})
    store.update_key_bindings({"pause": "escape"})
    return store


def test_export_then_import_restores_a_snapshot_into_another_store(
    tmp_path: Path,
) -> None:
    source = _populated_store(tmp_path / "source" / "save.json")
    exported = tmp_path / "backup" / "nested" / "exported.json"
    source.export_to(exported)

    saved_settings = source.settings
    saved_bindings = source.key_bindings
    saved_board = source.leaderboard(GameMode.TIMED, Difficulty.HARD)
    saved_stats = source.stats
    assert exported.exists()
    assert json.loads(exported.read_text(encoding="utf-8"))["version"] == 1

    source.record_game(record(999))
    source.update_settings({"fullscreen": True})
    assert source.settings != saved_settings

    target_path = tmp_path / "target" / "save.json"
    target = SaveStore(target_path)
    assert target.stats.total_games == 0

    target.import_from(exported)

    assert target.settings == saved_settings
    assert target.key_bindings == saved_bindings
    assert target.leaderboard(GameMode.TIMED, Difficulty.HARD) == saved_board
    assert target.stats == saved_stats
    reloaded = SaveStore(target_path)
    assert reloaded.settings == saved_settings
    assert reloaded.stats == saved_stats
    assert reloaded.leaderboard(GameMode.TIMED, Difficulty.HARD) == saved_board
    assert source.stats.total_games == 3

    # Exporting again overwrites the previously exported snapshot.
    source.export_to(exported)
    assert SaveStore(exported).stats.total_games == 3


def test_import_rejects_an_incompatible_version_and_keeps_current_state(
    tmp_path: Path,
) -> None:
    store = _populated_store(tmp_path / "current" / "save.json")
    payload = json.loads(store.path.read_text(encoding="utf-8"))
    payload["version"] = 2
    other = tmp_path / "future.json"
    other.write_text(json.dumps(payload), encoding="utf-8")
    before_bytes = store.path.read_bytes()
    before_settings = store.settings
    before_board = store.leaderboard(GameMode.TIMED, Difficulty.HARD)
    before_stats = store.stats

    with pytest.raises(UnsupportedSaveVersionError) as raised:
        store.import_from(other)

    assert raised.value.version == 2
    assert "版本" in str(raised.value)
    assert store.path.read_bytes() == before_bytes
    assert store.settings == before_settings
    assert store.leaderboard(GameMode.TIMED, Difficulty.HARD) == before_board
    assert store.stats == before_stats
    assert SaveStore(other).settings == dict(DEFAULT_SETTINGS)


def test_import_rejects_a_missing_version_as_an_invalid_save(
    tmp_path: Path,
) -> None:
    store = _populated_store(tmp_path / "save.json")
    payload = json.loads(store.path.read_text(encoding="utf-8"))
    del payload["version"]
    other = tmp_path / "no-version.json"
    other.write_text(json.dumps(payload), encoding="utf-8")
    before_bytes = store.path.read_bytes()

    with pytest.raises(SaveValidationError) as raised:
        store.import_from(other)

    assert not isinstance(raised.value, UnsupportedSaveVersionError)
    assert store.path.read_bytes() == before_bytes


def _break_leaderboard_type(payload: dict[str, Any]) -> None:
    payload["leaderboards"]["endless:normal"] = "not a list"


def _drop_stats(payload: dict[str, Any]) -> None:
    del payload["stats"]


def _break_setting_type(payload: dict[str, Any]) -> None:
    payload["settings"]["show_timer"] = "yes"


def _unknown_setting(payload: dict[str, Any]) -> None:
    payload["settings"]["unknown_setting"] = True


def _too_many_entries(payload: dict[str, Any]) -> None:
    entry = {
        "score": 10,
        "cleared_layers": 0,
        "survival_time_ms": 1000,
        "date": "2026-12-22T20:00:00+08:00",
    }
    payload["leaderboards"]["endless:normal"] = [dict(entry) for _ in range(6)]


def _missing_entry_field(payload: dict[str, Any]) -> None:
    del payload["leaderboards"]["timed:hard"][0]["date"]


def _boolean_score(payload: dict[str, Any]) -> None:
    payload["leaderboards"]["endless:normal"] = [
        {
            "score": True,
            "cleared_layers": 0,
            "survival_time_ms": 1000,
            "date": "2026-12-22T20:00:00+08:00",
        }
    ]


def _negative_total(payload: dict[str, Any]) -> None:
    payload["stats"]["total_games"] = -1


def _unknown_combo(payload: dict[str, Any]) -> None:
    leaderboards = payload["leaderboards"]
    leaderboards["endless:impossible"] = leaderboards.pop("endless:normal")


def _unsorted_leaderboard(payload: dict[str, Any]) -> None:
    payload["leaderboards"]["endless:normal"] = [
        {
            "score": 10,
            "cleared_layers": 0,
            "survival_time_ms": 1000,
            "date": "2026-12-22T20:00:00+08:00",
        },
        {
            "score": 90,
            "cleared_layers": 0,
            "survival_time_ms": 1000,
            "date": "2026-12-22T20:00:00+08:00",
        },
    ]


def _invalid_date(payload: dict[str, Any]) -> None:
    payload["leaderboards"]["timed:hard"][0]["date"] = "yesterday"


def _unknown_action(payload: dict[str, Any]) -> None:
    payload["key_bindings"]["jump"] = "j"


def _conflicting_key_bindings(payload: dict[str, Any]) -> None:
    payload["key_bindings"]["move_right"] = payload["key_bindings"]["move_left"]


def _missing_combo_best(payload: dict[str, Any]) -> None:
    del payload["stats"]["by_combination"]["timed:hard"]


def _extra_top_level_key(payload: dict[str, Any]) -> None:
    payload["notes"] = "should not be part of a v1 save"


@pytest.mark.parametrize(
    "corrupt",
    [
        _break_leaderboard_type,
        _drop_stats,
        _break_setting_type,
        _unknown_setting,
        _too_many_entries,
        _missing_entry_field,
        _boolean_score,
        _negative_total,
        _unknown_combo,
        _unsorted_leaderboard,
        _invalid_date,
        _unknown_action,
        _conflicting_key_bindings,
        _missing_combo_best,
        _extra_top_level_key,
    ],
)
def test_import_rejects_malformed_structure_without_overwriting(
    tmp_path: Path, corrupt: Any
) -> None:
    store = _populated_store(tmp_path / "current" / "save.json")
    payload = json.loads(store.path.read_text(encoding="utf-8"))
    corrupt(payload)
    other = tmp_path / "malformed.json"
    other.write_text(json.dumps(payload), encoding="utf-8")
    before_bytes = store.path.read_bytes()
    before_settings = store.settings
    before_board = store.leaderboard(GameMode.TIMED, Difficulty.HARD)
    before_stats = store.stats

    with pytest.raises(SaveValidationError):
        store.import_from(other)

    assert store.path.read_bytes() == before_bytes
    assert store.settings == before_settings
    assert store.leaderboard(GameMode.TIMED, Difficulty.HARD) == before_board
    assert store.stats == before_stats


def test_import_rejects_invalid_json_and_missing_files(tmp_path: Path) -> None:
    store = _populated_store(tmp_path / "save.json")
    before_bytes = store.path.read_bytes()
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")

    with pytest.raises(SaveValidationError):
        store.import_from(broken)
    with pytest.raises(SaveError):
        store.import_from(tmp_path / "does-not-exist.json")

    assert store.path.read_bytes() == before_bytes
    assert store.stats.total_games == 2
