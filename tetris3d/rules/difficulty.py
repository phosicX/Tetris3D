from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

MINIMUM_FALL_INTERVAL_MS = 50
DEFAULT_INTERVAL_SCALE_PER_LEVEL = 0.8


class Difficulty(StrEnum):
    EASY = "easy"
    NORMAL = "normal"
    HARD = "hard"


@dataclass(frozen=True)
class FallSpeedCurve:
    """Maps a level to the natural fall interval in milliseconds."""

    initial_interval_ms: int
    minimum_interval_ms: int = MINIMUM_FALL_INTERVAL_MS
    interval_scale_per_level: float = DEFAULT_INTERVAL_SCALE_PER_LEVEL

    def __post_init__(self) -> None:
        if self.initial_interval_ms <= 0:
            raise ValueError("initial_interval_ms must be positive")
        if self.minimum_interval_ms <= 0:
            raise ValueError("minimum_interval_ms must be positive")
        if self.minimum_interval_ms > self.initial_interval_ms:
            raise ValueError(
                "minimum_interval_ms must not exceed initial_interval_ms"
            )
        if not 0 < self.interval_scale_per_level <= 1:
            raise ValueError(
                "interval_scale_per_level must be in the range (0, 1]"
            )

    def interval_ms(self, level: int) -> int:
        if level < 1:
            raise ValueError("level must be at least 1")
        scaled = self.initial_interval_ms * (
            self.interval_scale_per_level ** (level - 1)
        )
        return max(self.minimum_interval_ms, round(scaled))


DEFAULT_DIFFICULTY_CURVES: Mapping[Difficulty, FallSpeedCurve] = (
    MappingProxyType(
        {
            Difficulty.EASY: FallSpeedCurve(initial_interval_ms=1000),
            Difficulty.NORMAL: FallSpeedCurve(initial_interval_ms=600),
            Difficulty.HARD: FallSpeedCurve(initial_interval_ms=350),
        }
    )
)
