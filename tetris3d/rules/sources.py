from __future__ import annotations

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
