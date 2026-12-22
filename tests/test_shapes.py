from __future__ import annotations

from tetris3d.rules.shapes import SHAPE_RGB, SHAPES, TetracubeKind


def test_every_tetracube_kind_has_four_cells_and_a_distinct_fixed_color() -> None:
    assert set(SHAPES) == set(TetracubeKind)
    assert set(SHAPE_RGB) == set(TetracubeKind)
    assert len(set(SHAPE_RGB.values())) == len(TetracubeKind)

    for cells in SHAPES.values():
        assert len(cells) == 4
        assert len(set(cells)) == 4
