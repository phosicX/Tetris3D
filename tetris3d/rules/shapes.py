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
