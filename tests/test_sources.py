from __future__ import annotations

import random

from tetris3d.rules.shapes import TetracubeKind
from tetris3d.rules.sources import ShuffledTetracubeSource


def test_shuffled_source_emits_every_kind_once_per_set() -> None:
    source = ShuffledTetracubeSource(random.Random(2026))

    first_set = [source.next_kind() for _ in range(8)]
    second_set = [source.next_kind() for _ in range(8)]

    assert sorted(first_set) == sorted(TetracubeKind)
    assert sorted(second_set) == sorted(TetracubeKind)


def test_shuffled_source_is_deterministic_with_an_injected_rng() -> None:
    first = ShuffledTetracubeSource(random.Random(7))
    second = ShuffledTetracubeSource(random.Random(7))

    assert [first.next_kind() for _ in range(16)] == [
        second.next_kind() for _ in range(16)
    ]
