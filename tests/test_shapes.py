from __future__ import annotations

from tetris3d.rules.shapes import SHAPES, TetracubeKind


def test_every_tetracube_kind_has_four_distinct_cells() -> None:
    assert set(SHAPES) == set(TetracubeKind)

    for cells in SHAPES.values():
        assert len(cells) == 4
        assert len(set(cells)) == 4
