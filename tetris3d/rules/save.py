from __future__ import annotations

import json
import logging
import math
import os
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import Final, TypeAlias, TypeVar

from tetris3d.camera import (
    DEFAULT_HORIZONTAL_VIEW_DIRECTION,
    DEFAULT_SENSITIVITY,
    MAX_SENSITIVITY,
    MIN_SENSITIVITY,
    HorizontalViewDirection,
)
from tetris3d.rules.difficulty import Difficulty
from tetris3d.rules.game import GameSnapshot
from tetris3d.rules.modes import GameMode

SAVE_VERSION: Final[int] = 1
TOP_SCORES_PER_COMBINATION: Final[int] = 5
SAVE_DIRECTORY_NAME: Final[str] = "Tetris3D"
SAVE_FILENAME: Final[str] = "save.json"
MIN_MASTER_VOLUME: Final[float] = 0.0
MAX_MASTER_VOLUME: Final[float] = 1.0
DEFAULT_MASTER_VOLUME: Final[float] = 0.8

# Settings are stored now so later settings screens can build on them. Their
# names and ranges follow the game's specification.
DEFAULT_SETTINGS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "ghost_piece": True,
        "next_preview": True,
        "show_timer": True,
        "mouse_sensitivity": DEFAULT_SENSITIVITY,
        "sound_enabled": True,
        "master_volume": DEFAULT_MASTER_VOLUME,
        "fullscreen": False,
        "horizontal_view_direction": (
            DEFAULT_HORIZONTAL_VIEW_DIRECTION.value
        ),
    }
)

# One key per action; the renderer interprets these names when it handles
# input. Escape stays a fixed "back" key outside gameplay.
DEFAULT_KEY_BINDINGS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "move_left": "a",
        "move_right": "d",
        "move_forward": "w",
        "move_backward": "s",
        "rotate_z_negative": "q",
        "rotate_z_positive": "e",
        "rotate_x_negative": "r",
        "rotate_x_positive": "f",
        "rotate_y_negative": "t",
        "rotate_y_positive": "g",
        "soft_drop": "left shift",
        "hard_drop": "space",
        "hold": "c",
        "pause": "p",
        "orbit_left": "left arrow",
        "orbit_right": "right arrow",
        "pitch_up": "up arrow",
        "pitch_down": "down arrow",
        "zoom_in": "page up",
        "zoom_out": "page down",
    }
)

_NAMED_KEYS: Final[frozenset[str]] = frozenset(
    {
        "space",
        "escape",
        "enter",
        "tab",
        "backspace",
        "delete",
        "insert",
        "home",
        "end",
        "page up",
        "page down",
        "left arrow",
        "right arrow",
        "up arrow",
        "down arrow",
        "left shift",
        "right shift",
        "left control",
        "right control",
        "left alt",
        "right alt",
        "caps lock",
        "num lock",
        "scroll lock",
        "print screen",
        "pause",
    }
    | {f"f{index}" for index in range(1, 13)}
)

_SCORE_ENTRY_KEYS: Final[frozenset[str]] = frozenset(
    {"score", "cleared_layers", "survival_time_ms", "date"}
)
_STAT_KEYS: Final[frozenset[str]] = frozenset(
    {
        "total_games",
        "total_cleared_layers",
        "longest_survival_ms",
        "max_combo",
        "by_combination",
    }
)
_COMBINATION_BEST_KEYS: Final[frozenset[str]] = frozenset(
    {"high_score", "max_combo"}
)
_SAVE_KEYS: Final[frozenset[str]] = frozenset(
    {"version", "settings", "key_bindings", "leaderboards", "stats"}
)
_SETTING_KEYS: Final[frozenset[str]] = frozenset(DEFAULT_SETTINGS)
_KEY_BINDING_ACTIONS: Final[frozenset[str]] = frozenset(DEFAULT_KEY_BINDINGS)

Clock: TypeAlias = Callable[[], datetime]
T = TypeVar("T")


class SaveError(Exception):
    """Base class for failures raised while using a save file."""


class SaveValidationError(SaveError, ValueError):
    """The save payload is malformed or holds a value outside its range."""


class UnsupportedSaveVersionError(SaveValidationError):
    """The save file was written by an incompatible version of the game."""

    def __init__(self, version: int) -> None:
        self.version = version
        super().__init__(
            f"不兼容的存档版本：{version}（当前仅支持版本 {SAVE_VERSION}）。"
        )


class KeyBindingConflictError(SaveValidationError):
    """Two actions were assigned the same key."""

    def __init__(
        self,
        key: str,
        first_action: str,
        second_action: str,
    ) -> None:
        self.key = key
        self.first_action = first_action
        self.second_action = second_action
        super().__init__(
            f"键位冲突：{first_action} 与 {second_action} "
            f"不能同时绑定到 {key}。"
        )


@dataclass(frozen=True)
class ScoreEntry:
    """One finished game as shown in a leaderboard."""

    score: int
    cleared_layers: int
    survival_time_ms: int
    date: str


@dataclass(frozen=True)
class CombinationBest:
    """All-time bests for one 模式 × 难度 combination."""

    high_score: int = 0
    max_combo: int = 0


@dataclass(frozen=True)
class Stats:
    """Global and per-combination aggregates over every finished game."""

    total_games: int
    total_cleared_layers: int
    longest_survival_ms: int
    max_combo: int
    best_by_combination: Mapping[str, CombinationBest]


@dataclass(frozen=True)
class GameRecord:
    """The outcome of one finished game, ready to be recorded."""

    mode: GameMode
    difficulty: Difficulty
    score: int
    cleared_layers: int
    survival_time_ms: int
    max_combo: int

    @classmethod
    def from_snapshot(cls, snapshot: GameSnapshot) -> GameRecord:
        return cls(
            mode=snapshot.mode,
            difficulty=snapshot.difficulty,
            score=snapshot.score,
            cleared_layers=snapshot.total_cleared_layers,
            survival_time_ms=snapshot.elapsed_time_ms,
            max_combo=snapshot.max_combo,
        )


@dataclass(frozen=True)
class _SaveData:
    settings: dict[str, object]
    key_bindings: dict[str, str]
    leaderboards: dict[str, tuple[ScoreEntry, ...]]
    stats: Stats


ALL_COMBINATIONS: Final[tuple[tuple[GameMode, Difficulty], ...]] = tuple(
    (mode, difficulty) for mode in GameMode for difficulty in Difficulty
)


def combination_id(mode: GameMode, difficulty: Difficulty) -> str:
    """Return the save-file key for a 模式 × 难度 combination."""
    return f"{GameMode(mode).value}:{Difficulty(difficulty).value}"


ALL_COMBINATION_IDS: Final[tuple[str, ...]] = tuple(
    combination_id(mode, difficulty) for mode, difficulty in ALL_COMBINATIONS
)


def default_save_path() -> Path:
    """Return ``%APPDATA%\\Tetris3D\\save.json`` on Windows."""
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base / SAVE_DIRECTORY_NAME / SAVE_FILENAME


def _local_now() -> datetime:
    return datetime.now().astimezone()


def _empty_best_by_combination() -> dict[str, CombinationBest]:
    return {
        combination: CombinationBest()
        for combination in ALL_COMBINATION_IDS
    }


def _default_stats() -> Stats:
    return Stats(
        total_games=0,
        total_cleared_layers=0,
        longest_survival_ms=0,
        max_combo=0,
        best_by_combination=_empty_best_by_combination(),
    )


def _default_settings() -> dict[str, object]:
    return dict(DEFAULT_SETTINGS)


def _default_key_bindings() -> dict[str, str]:
    return dict(DEFAULT_KEY_BINDINGS)


def _default_leaderboards() -> dict[str, tuple[ScoreEntry, ...]]:
    return {combination: () for combination in ALL_COMBINATION_IDS}


def _default_data() -> _SaveData:
    return _SaveData(
        settings=_default_settings(),
        key_bindings=_default_key_bindings(),
        leaderboards=_default_leaderboards(),
        stats=_default_stats(),
    )


def _require_mapping(value: object, what: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise SaveValidationError(f"{what}必须是 JSON 对象。")
    for key in value:
        if not isinstance(key, str):
            raise SaveValidationError(f"{what}的字段名必须是文字。")
    return value


def _require_exact_keys(
    mapping: Mapping[str, object],
    expected: frozenset[str],
    what: str,
) -> None:
    missing = sorted(expected.difference(mapping))
    if missing:
        raise SaveValidationError(
            f"{what}缺少字段：{'、'.join(missing)}。"
        )
    extra = sorted(key for key in mapping if key not in expected)
    if extra:
        raise SaveValidationError(
            f"{what}包含未知字段：{'、'.join(extra)}。"
        )


def _require_non_negative_int(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SaveValidationError(f"{what}必须是非负整数。")
    return value


def _require_bool(value: object, what: str) -> bool:
    if not isinstance(value, bool):
        raise SaveValidationError(f"{what}必须是 true 或 false。")
    return value


def _require_number(value: object, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SaveValidationError(f"{what}必须是数字。")
    number = float(value)
    if not math.isfinite(number):
        raise SaveValidationError(f"{what}必须是有限数字。")
    return number


def _parse_settings(value: object) -> dict[str, object]:
    raw = _require_mapping(value, "设置")
    settings = dict(raw)
    if "horizontal_view_direction" not in settings:
        # Saves written before 水平视角方向 existed omit the setting; fill it
        # with the default so the rest of the settings block stays intact.
        settings["horizontal_view_direction"] = DEFAULT_SETTINGS[
            "horizontal_view_direction"
        ]
    _require_exact_keys(settings, _SETTING_KEYS, "设置")
    sensitivity = _require_number(
        settings["mouse_sensitivity"], "设置 mouse_sensitivity"
    )
    if not MIN_SENSITIVITY <= sensitivity <= MAX_SENSITIVITY:
        raise SaveValidationError(
            "设置 mouse_sensitivity 必须在 "
            f"{MIN_SENSITIVITY} 到 {MAX_SENSITIVITY} 之间。"
        )
    volume = _require_number(
        settings["master_volume"], "设置 master_volume"
    )
    if not MIN_MASTER_VOLUME <= volume <= MAX_MASTER_VOLUME:
        raise SaveValidationError(
            f"设置 master_volume 必须在 {MIN_MASTER_VOLUME:g} 到 "
            f"{MAX_MASTER_VOLUME:g} 之间。"
        )
    horizontal_view_direction = settings["horizontal_view_direction"]
    if not isinstance(horizontal_view_direction, str):
        raise SaveValidationError(
            "设置 horizontal_view_direction 必须是字符串。"
        )
    try:
        parsed_horizontal_view_direction = HorizontalViewDirection(
            horizontal_view_direction
        ).value
    except ValueError as exc:
        allowed_directions = " 或 ".join(
            direction.value for direction in HorizontalViewDirection
        )
        raise SaveValidationError(
            "设置 horizontal_view_direction 必须是 "
            f"{allowed_directions}。"
        ) from exc
    return {
        "ghost_piece": _require_bool(
            settings["ghost_piece"], "设置 ghost_piece"
        ),
        "next_preview": _require_bool(
            settings["next_preview"], "设置 next_preview"
        ),
        "show_timer": _require_bool(
            settings["show_timer"], "设置 show_timer"
        ),
        "mouse_sensitivity": sensitivity,
        "sound_enabled": _require_bool(
            settings["sound_enabled"], "设置 sound_enabled"
        ),
        "master_volume": volume,
        "fullscreen": _require_bool(
            settings["fullscreen"], "设置 fullscreen"
        ),
        "horizontal_view_direction": parsed_horizontal_view_direction,
    }


def _parse_key_bindings(value: object) -> dict[str, str]:
    raw = _require_mapping(value, "键位")
    _require_exact_keys(raw, _KEY_BINDING_ACTIONS, "键位")
    parsed: dict[str, str] = {}
    for action in DEFAULT_KEY_BINDINGS:
        key = raw[action]
        if not isinstance(key, str) or not key.strip():
            raise SaveValidationError(f"键位 {action} 必须是非空字符串。")
        normalized = key.strip().lower()
        if not _is_valid_key_name(normalized):
            raise SaveValidationError(
                f"键位 {action} 不是有效按键：{key!r}。"
            )
        if normalized == "escape" and action != "pause":
            raise SaveValidationError("键位 escape 只能绑定到 pause。")
        parsed[action] = normalized
    _require_unique_key_bindings(parsed)
    return parsed


def _is_valid_key_name(key: str) -> bool:
    if len(key) == 1:
        return key.isascii() and key.isprintable()
    return key in _NAMED_KEYS


def _require_unique_key_bindings(bindings: Mapping[str, str]) -> None:
    owners: dict[str, str] = {}
    for action in DEFAULT_KEY_BINDINGS:
        key = bindings[action]
        owner = owners.get(key)
        if owner is not None:
            raise KeyBindingConflictError(key, owner, action)
        owners[key] = action


def _parse_score_entry(value: object, what: str) -> ScoreEntry:
    raw = _require_mapping(value, what)
    _require_exact_keys(raw, _SCORE_ENTRY_KEYS, what)
    date = raw["date"]
    if not isinstance(date, str):
        raise SaveValidationError(f"{what}.date 必须是日期时间字符串。")
    try:
        datetime.fromisoformat(date)
    except ValueError as exc:
        raise SaveValidationError(
            f"{what}.date 不是有效的 ISO 8601 日期时间。"
        ) from exc
    return ScoreEntry(
        score=_require_non_negative_int(raw["score"], f"{what}.score"),
        cleared_layers=_require_non_negative_int(
            raw["cleared_layers"], f"{what}.cleared_layers"
        ),
        survival_time_ms=_require_non_negative_int(
            raw["survival_time_ms"], f"{what}.survival_time_ms"
        ),
        date=date,
    )


def _parse_leaderboards(value: object) -> dict[str, tuple[ScoreEntry, ...]]:
    raw = _require_mapping(value, "排行榜")
    _require_exact_keys(raw, frozenset(ALL_COMBINATION_IDS), "排行榜")
    parsed: dict[str, tuple[ScoreEntry, ...]] = {}
    for combination in ALL_COMBINATION_IDS:
        entries_value = raw[combination]
        if not isinstance(entries_value, list):
            raise SaveValidationError(f"排行榜 {combination} 必须是数组。")
        if len(entries_value) > TOP_SCORES_PER_COMBINATION:
            raise SaveValidationError(
                f"排行榜 {combination} 最多保存 "
                f"{TOP_SCORES_PER_COMBINATION} 条记录。"
            )
        entries = tuple(
            _parse_score_entry(item, f"排行榜 {combination}[{index}]")
            for index, item in enumerate(entries_value)
        )
        for earlier, later in zip(entries, entries[1:]):
            if earlier.score < later.score:
                raise SaveValidationError(
                    f"排行榜 {combination} 必须按分数从高到低排列。"
                )
        parsed[combination] = entries
    return parsed


def _parse_stats(value: object) -> Stats:
    raw = _require_mapping(value, "统计")
    _require_exact_keys(raw, _STAT_KEYS, "统计")
    by_combination_raw = _require_mapping(
        raw["by_combination"], "统计 by_combination"
    )
    _require_exact_keys(
        by_combination_raw, frozenset(ALL_COMBINATION_IDS), "统计 by_combination"
    )
    best_by_combination: dict[str, CombinationBest] = {}
    for combination in ALL_COMBINATION_IDS:
        entry = _require_mapping(
            by_combination_raw[combination],
            f"统计 by_combination {combination}",
        )
        _require_exact_keys(
            entry,
            _COMBINATION_BEST_KEYS,
            f"统计 by_combination {combination}",
        )
        best_by_combination[combination] = CombinationBest(
            high_score=_require_non_negative_int(
                entry["high_score"],
                f"统计 by_combination {combination}.high_score",
            ),
            max_combo=_require_non_negative_int(
                entry["max_combo"],
                f"统计 by_combination {combination}.max_combo",
            ),
        )
    return Stats(
        total_games=_require_non_negative_int(
            raw["total_games"], "统计 total_games"
        ),
        total_cleared_layers=_require_non_negative_int(
            raw["total_cleared_layers"], "统计 total_cleared_layers"
        ),
        longest_survival_ms=_require_non_negative_int(
            raw["longest_survival_ms"], "统计 longest_survival_ms"
        ),
        max_combo=_require_non_negative_int(raw["max_combo"], "统计 max_combo"),
        best_by_combination=best_by_combination,
    )


def _parse_payload(payload: object) -> _SaveData:
    raw = _require_mapping(payload, "存档")
    version = raw.get("version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise SaveValidationError("存档缺少有效的版本号。")
    if version != SAVE_VERSION:
        raise UnsupportedSaveVersionError(version)
    _require_exact_keys(raw, _SAVE_KEYS, "存档")
    return _SaveData(
        settings=_parse_settings(raw["settings"]),
        key_bindings=_parse_key_bindings(raw["key_bindings"]),
        leaderboards=_parse_leaderboards(raw["leaderboards"]),
        stats=_parse_stats(raw["stats"]),
    )


def _parse_or_default(
    value: object,
    parser: Callable[[object], T],
    default: Callable[[], T],
) -> T:
    try:
        return parser(value)
    except SaveValidationError:
        return default()


def _parse_payload_with_fallbacks(payload: object) -> _SaveData:
    """Parse each save section independently, defaulting only bad sections.

    Used while loading a save. Explicit imports stay strict and reject the
    whole payload through ``_parse_payload``.
    """
    raw = _require_mapping(payload, "存档")
    version = raw.get("version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise SaveValidationError("存档缺少有效的版本号。")
    if version != SAVE_VERSION:
        raise UnsupportedSaveVersionError(version)
    return _SaveData(
        settings=_parse_or_default(
            raw.get("settings"), _parse_settings, _default_settings
        ),
        key_bindings=_parse_or_default(
            raw.get("key_bindings"),
            _parse_key_bindings,
            _default_key_bindings,
        ),
        leaderboards=_parse_or_default(
            raw.get("leaderboards"),
            _parse_leaderboards,
            _default_leaderboards,
        ),
        stats=_parse_or_default(
            raw.get("stats"), _parse_stats, _default_stats
        ),
    )


def _parse_save_text(text: str) -> _SaveData:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SaveValidationError(f"存档不是有效的 JSON：{exc.msg}。") from exc
    return _parse_payload(payload)


def _score_entry_to_payload(entry: ScoreEntry) -> dict[str, object]:
    return {
        "score": entry.score,
        "cleared_layers": entry.cleared_layers,
        "survival_time_ms": entry.survival_time_ms,
        "date": entry.date,
    }


def _data_to_payload(data: _SaveData) -> dict[str, object]:
    return {
        "version": SAVE_VERSION,
        "settings": {
            key: data.settings[key] for key in DEFAULT_SETTINGS
        },
        "key_bindings": {
            action: data.key_bindings[action]
            for action in DEFAULT_KEY_BINDINGS
        },
        "leaderboards": {
            combination: [
                _score_entry_to_payload(entry)
                for entry in data.leaderboards[combination]
            ]
            for combination in ALL_COMBINATION_IDS
        },
        "stats": {
            "total_games": data.stats.total_games,
            "total_cleared_layers": data.stats.total_cleared_layers,
            "longest_survival_ms": data.stats.longest_survival_ms,
            "max_combo": data.stats.max_combo,
            "by_combination": {
                combination: {
                    "high_score": data.stats.best_by_combination[
                        combination
                    ].high_score,
                    "max_combo": data.stats.best_by_combination[
                        combination
                    ].max_combo,
                }
                for combination in ALL_COMBINATION_IDS
            },
        },
    }


def _write_payload(path: Path, payload: Mapping[str, object]) -> None:
    """Write JSON atomically so an interrupted save never truncates a file."""
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(
            descriptor, "w", encoding="utf-8", newline="\n"
        ) as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


_LOGGER = logging.getLogger(__name__)


class SaveStore:
    """Read, validate and write the versioned single-file Tetris3D save."""

    def __init__(
        self,
        path: str | Path | None = None,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._path = Path(path) if path is not None else default_save_path()
        self._clock: Clock = clock or _local_now
        self._data = _default_data()
        self.load()

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> None:
        """Reload from disk; unusable files fall back to defaults."""
        try:
            text = self._path.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            self._data = _default_data()
            return
        except (OSError, UnicodeDecodeError) as exc:
            _LOGGER.warning("无法读取存档 %s，使用默认存档：%s", self._path, exc)
            self._data = _default_data()
            return
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            _LOGGER.warning(
                "存档 %s 不是有效的 JSON，使用默认存档：%s",
                self._path,
                exc,
            )
            self._data = _default_data()
            return
        try:
            self._data = _parse_payload_with_fallbacks(payload)
        except SaveValidationError as exc:
            _LOGGER.warning("存档 %s 无效，使用默认存档：%s", self._path, exc)
            self._data = _default_data()

    def save(self) -> None:
        """Persist the current in-memory state to the backing file."""
        _write_payload(self._path, _data_to_payload(self._data))

    def export_to(self, path: str | Path) -> None:
        """Write the current save to ``path`` without changing this store."""
        _write_payload(Path(path), _data_to_payload(self._data))

    def import_from(self, path: str | Path) -> None:
        """Replace this store with the validated save read from ``path``.

        Nothing is changed when the source cannot be read or does not match
        the current version and schema. The caller asks the player before
        calling this because the current save is overwritten.
        """
        source = Path(path)
        try:
            text = source.read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise SaveError(f"无法读取存档文件 {source}：{exc}") from exc
        except UnicodeDecodeError as exc:
            raise SaveValidationError("存档文件不是有效的 UTF-8 文本。") from exc
        data = _parse_save_text(text)
        self._commit(data)

    @property
    def settings(self) -> dict[str, object]:
        return dict(self._data.settings)

    @property
    def key_bindings(self) -> dict[str, str]:
        return dict(self._data.key_bindings)

    @property
    def stats(self) -> Stats:
        return replace(
            self._data.stats,
            best_by_combination=dict(self._data.stats.best_by_combination),
        )

    def leaderboard(
        self, mode: GameMode, difficulty: Difficulty
    ) -> tuple[ScoreEntry, ...]:
        return self._data.leaderboards[combination_id(mode, difficulty)]

    def best_for(
        self, mode: GameMode, difficulty: Difficulty
    ) -> CombinationBest:
        return self._data.stats.best_by_combination[
            combination_id(mode, difficulty)
        ]

    def update_settings(self, changes: Mapping[str, object]) -> None:
        merged = {**self._data.settings, **dict(changes)}
        settings = _parse_settings(merged)
        self._commit(replace(self._data, settings=settings))

    def update_key_bindings(self, changes: Mapping[str, str]) -> None:
        merged = {**self._data.key_bindings, **dict(changes)}
        key_bindings = _parse_key_bindings(merged)
        self._commit(replace(self._data, key_bindings=key_bindings))

    def record_game(self, result: GameRecord) -> int | None:
        """Add a finished game to its leaderboard and to the statistics.

        Returns the 1-based leaderboard position the result earned, or
        ``None`` when it did not reach the Top 5.
        """
        mode = GameMode(result.mode)
        difficulty = Difficulty(result.difficulty)
        score = _require_non_negative_int(result.score, "成绩 score")
        cleared = _require_non_negative_int(
            result.cleared_layers, "成绩 cleared_layers"
        )
        survival = _require_non_negative_int(
            result.survival_time_ms, "成绩 survival_time_ms"
        )
        max_combo = _require_non_negative_int(
            result.max_combo, "成绩 max_combo"
        )
        key = combination_id(mode, difficulty)
        entry = ScoreEntry(
            score=score,
            cleared_layers=cleared,
            survival_time_ms=survival,
            date=self._clock().isoformat(timespec="seconds"),
        )
        entries = [*self._data.leaderboards[key], entry]
        entries.sort(key=lambda item: item.score, reverse=True)
        top = tuple(entries[:TOP_SCORES_PER_COMBINATION])
        rank = next(
            (
                position
                for position, candidate in enumerate(top, start=1)
                if candidate is entry
            ),
            None,
        )

        stats = self._data.stats
        previous_best = stats.best_by_combination[key]
        updated_stats = replace(
            stats,
            total_games=stats.total_games + 1,
            total_cleared_layers=stats.total_cleared_layers + cleared,
            longest_survival_ms=max(stats.longest_survival_ms, survival),
            max_combo=max(stats.max_combo, max_combo),
            best_by_combination={
                **stats.best_by_combination,
                key: CombinationBest(
                    high_score=max(previous_best.high_score, score),
                    max_combo=max(previous_best.max_combo, max_combo),
                ),
            },
        )
        self._commit(
            replace(
                self._data,
                leaderboards={**self._data.leaderboards, key: top},
                stats=updated_stats,
            )
        )
        return rank

    def _commit(self, data: _SaveData) -> None:
        _write_payload(self._path, _data_to_payload(data))
        self._data = data
