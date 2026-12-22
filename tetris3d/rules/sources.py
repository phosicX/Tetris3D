from __future__ import annotations

import random
from typing import Protocol

from tetris3d.rules.shapes import TetracubeKind


class PieceSource(Protocol):
    """Supplies the kind of each newly spawned piece."""

    def next_kind(self) -> TetracubeKind: ...


class BagPieceSource:
    """An 8-bag randomiser: every kind appears once per shuffled bag."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        self._bag: list[TetracubeKind] = []

    def next_kind(self) -> TetracubeKind:
        if not self._bag:
            self._bag = list(TetracubeKind)
            self._rng.shuffle(self._bag)
        return self._bag.pop()
