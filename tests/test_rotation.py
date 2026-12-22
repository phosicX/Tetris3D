from __future__ import annotations

import pytest

from tetris3d.rules.game import (
    KICK_OFFSETS,
    GameSession,
    RotationAxis,
)
from tetris3d.rules.shapes import TetracubeKind

L_AT_Z6 = frozenset(
    {(1, 1, 6), (2, 1, 6), (3, 1, 6), (1, 2, 6)}
)


class FixedTetracubes:
    def __init__(self, kind: TetracubeKind) -> None:
        self._kind = kind

    def next_kind(self) -> TetracubeKind:
        return self._kind


def session_with(kind: TetracubeKind, *, fall_layers: int) -> GameSession:
    session = GameSession(tetracube_source=FixedTetracubes(kind))
    session.tick(fall_layers * 600)
    return session


def active_cells(session: GameSession) -> frozenset[tuple[int, int, int]]:
    active = session.snapshot().active_tetracube
    assert active is not None
    return active.cells


@pytest.mark.parametrize(
    ("axis", "direction", "expected"),
    [
        (
            RotationAxis.X,
            1,
            frozenset({(1, 1, 6), (2, 1, 6), (3, 1, 6), (1, 1, 7)}),
        ),
        (
            RotationAxis.X,
            -1,
            frozenset({(1, 1, 6), (2, 1, 6), (3, 1, 6), (1, 1, 5)}),
        ),
        (
            RotationAxis.Y,
            1,
            frozenset({(2, 1, 7), (2, 1, 6), (2, 1, 5), (2, 2, 7)}),
        ),
        (
            RotationAxis.Y,
            -1,
            frozenset({(2, 1, 5), (2, 1, 6), (2, 1, 7), (2, 2, 5)}),
        ),
        (
            RotationAxis.Z,
            1,
            frozenset({(2, 0, 6), (2, 1, 6), (2, 2, 6), (1, 0, 6)}),
        ),
        (
            RotationAxis.Z,
            -1,
            frozenset({(2, 2, 6), (2, 1, 6), (2, 0, 6), (3, 2, 6)}),
        ),
    ],
)
def test_rotate_turns_the_active_tetracube_around_world_axes(
    axis: RotationAxis,
    direction: int,
    expected: frozenset[tuple[int, int, int]],
) -> None:
    session = session_with(TetracubeKind.L, fall_layers=5)

    assert session.rotate(axis, direction) is True
    assert active_cells(session) == expected


@pytest.mark.parametrize("axis", list(RotationAxis))
def test_rotating_in_the_opposite_direction_restores_the_tetracube(
    axis: RotationAxis,
) -> None:
    session = session_with(TetracubeKind.L, fall_layers=5)
    before = active_cells(session)

    assert session.rotate(axis, 1) is True
    assert session.rotate(axis, -1) is True

    assert active_cells(session) == before


def test_rotate_rejects_directions_other_than_a_quarter_turn() -> None:
    session = session_with(TetracubeKind.L, fall_layers=5)

    with pytest.raises(ValueError):
        session.rotate(RotationAxis.X, 0)
    with pytest.raises(ValueError):
        session.rotate(RotationAxis.X, 2)


def test_rotation_kicks_the_tetracube_up_when_it_would_sink_into_the_floor() -> None:
    session = session_with(TetracubeKind.W, fall_layers=10)

    assert session.rotate(RotationAxis.X, -1) is True
    assert active_cells(session) == frozenset(
        {(1, 1, 1), (2, 1, 1), (1, 1, 0), (1, 2, 1)}
    )


def test_rotation_tries_configured_kick_offsets_in_order() -> None:
    session = GameSession(
        tetracube_source=FixedTetracubes(TetracubeKind.W),
        kick_offsets=((1, 1, 1), (0, 0, 1)),
    )
    session.tick(10 * 600)

    assert session.rotate(RotationAxis.X, -1) is True
    assert active_cells(session) == frozenset(
        {(2, 2, 1), (3, 2, 1), (2, 2, 0), (2, 3, 1)}
    )


def test_rotation_stays_in_place_when_every_kick_fails() -> None:
    session = session_with(TetracubeKind.I, fall_layers=11)
    before = active_cells(session)

    assert session.rotate(RotationAxis.Y, 1) is False
    assert active_cells(session) == before


def test_default_kick_offsets_cover_every_unit_neighbour_once() -> None:
    assert len(KICK_OFFSETS) == 26
    assert len(set(KICK_OFFSETS)) == 26
    assert KICK_OFFSETS[0] == (0, 0, 1)
    assert all(
        (dx, dy, dz) != (0, 0, 0)
        and max(abs(dx), abs(dy), abs(dz)) == 1
        for dx, dy, dz in KICK_OFFSETS
    )
