from __future__ import annotations

import random

from tetris3d.rules.shapes import TetracubeKind
from tetris3d.rules.sources import BagTetracubeSource


def test_bag_source_emits_every_kind_once_per_bag() -> None:
    source = BagTetracubeSource(random.Random(2026))

    first_bag = [source.next_kind() for _ in range(8)]
    second_bag = [source.next_kind() for _ in range(8)]

    assert sorted(first_bag) == sorted(TetracubeKind)
    assert sorted(second_bag) == sorted(TetracubeKind)


def test_bag_source_is_deterministic_with_an_injected_rng() -> None:
    first = BagTetracubeSource(random.Random(7))
    second = BagTetracubeSource(random.Random(7))

    assert [first.next_kind() for _ in range(16)] == [
        second.next_kind() for _ in range(16)
    ]
