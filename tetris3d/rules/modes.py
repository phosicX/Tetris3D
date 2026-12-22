from __future__ import annotations

from enum import StrEnum

TIME_LIMIT_PRESETS_SECONDS: tuple[int, ...] = (60, 120, 180, 300)
MIN_TIME_LIMIT_SECONDS = 10
MAX_TIME_LIMIT_SECONDS = 3600
TIME_LIMIT_ERROR = (
    f"Enter a whole number from {MIN_TIME_LIMIT_SECONDS} "
    f"to {MAX_TIME_LIMIT_SECONDS} seconds"
)


class GameMode(StrEnum):
    ENDLESS = "endless"
    TIMED = "timed"


def validate_time_limit_seconds(seconds: int) -> int:
    if isinstance(seconds, bool) or not isinstance(seconds, int):
        raise ValueError(TIME_LIMIT_ERROR)
    if not MIN_TIME_LIMIT_SECONDS <= seconds <= MAX_TIME_LIMIT_SECONDS:
        raise ValueError(TIME_LIMIT_ERROR)
    return seconds


def parse_time_limit_seconds(text: str) -> int:
    stripped = text.strip()
    digits = stripped[1:] if stripped[:1] in ("+", "-") else stripped
    if not digits.isascii() or not digits.isdigit():
        raise ValueError(TIME_LIMIT_ERROR)
    return validate_time_limit_seconds(int(stripped))
