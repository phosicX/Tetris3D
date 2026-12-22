from __future__ import annotations

import random
from collections import deque
from typing import Protocol

from tetris3d.rules.shapes import TetracubeKind


class TetracubeSource(Protocol):
    """Supplies the kind of each newly spawned tetracube."""

    def next_kind(self) -> TetracubeKind: ...


class CyclingTetracubeSource:
    """Supplies the eight kinds in a fixed, repeating order."""

    def __init__(self) -> None:
        self._kinds = tuple(TetracubeKind)
        self._next_index = 0

    def next_kind(self) -> TetracubeKind:
        kind = self._kinds[self._next_index]
        self._next_index = (self._next_index + 1) % len(self._kinds)
        return kind


class ShuffledTetracubeSource:
    """Supplies the eight kinds in shuffled sets of eight.

    The random source is injectable so tests can pin the shuffle order.
    """

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        self._queue: deque[TetracubeKind] = deque()

    def next_kind(self) -> TetracubeKind:
        if not self._queue:
            batch = list(TetracubeKind)
            self._rng.shuffle(batch)
            self._queue.extend(batch)
        return self._queue.popleft()
