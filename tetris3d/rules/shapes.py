from __future__ import annotations

from enum import StrEnum

type Cell = tuple[int, int, int]


class TetracubeKind(StrEnum):
    """The eight tetracubes.

    Coordinates are normalised to start at (0, 0, 0). Width is x, depth is y
    and height is z.
    """

    I = "I"
    O = "O"
    T = "T"
    L = "L"
    S = "S"
    W = "W"
    V = "V"
    REVERSED_V = "REVERSED_V"


SHAPES: dict[TetracubeKind, tuple[Cell, ...]] = {
    TetracubeKind.I: ((0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0)),
    TetracubeKind.O: ((0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)),
    TetracubeKind.T: ((0, 0, 0), (1, 0, 0), (2, 0, 0), (1, 1, 0)),
    TetracubeKind.L: ((0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 1, 0)),
    TetracubeKind.S: ((0, 0, 0), (1, 0, 0), (1, 1, 0), (2, 1, 0)),
    TetracubeKind.W: ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)),
    TetracubeKind.V: ((0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 0, 1)),
    TetracubeKind.REVERSED_V: (
        (1, 0, 0),
        (0, 0, 1),
        (1, 0, 1),
        (0, 1, 1),
    ),
}

SHAPE_RGB: dict[TetracubeKind, tuple[int, int, int]] = {
    TetracubeKind.I: (80, 220, 255),
    TetracubeKind.O: (255, 214, 70),
    TetracubeKind.T: (190, 110, 255),
    TetracubeKind.L: (255, 150, 70),
    TetracubeKind.S: (110, 225, 125),
    TetracubeKind.W: (100, 145, 255),
    TetracubeKind.V: (255, 105, 125),
    TetracubeKind.REVERSED_V: (70, 205, 185),
}
