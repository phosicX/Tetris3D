from __future__ import annotations

from panda3d.core import NodePath, Point3, Vec3
from ursina import (
    Entity,
    Text,
    Ursina,
    camera,
    color,
    destroy,
    held_keys,
    scene,
    time,
    window,
)
from ursina.shaders import unlit_shader

from tetris3d.rules.game import (
    BOARD_DEPTH,
    BOARD_HEIGHT,
    BOARD_WIDTH,
    GameSession,
    RotationAxis,
)
from tetris3d.rules.shapes import (
    SHAPE_RGB,
    SHAPES,
    Cell,
    TetracubeKind,
)

WINDOW_SIZE = (1280, 720)
CELL_SCALE = 0.92
PREVIEW_SCALE = 0.6
NEXT_PREVIEW_POSITION = (-6.5, 11.0, 0.0)
HOLD_PREVIEW_POSITION = (6.5, 11.0, 0.0)

SHAPE_COLORS = {
    kind: color.rgba32(*rgb) for kind, rgb in SHAPE_RGB.items()
}

type CubeEntity = tuple[Entity, TetracubeKind]


def cell_to_world(cell: Cell) -> tuple[float, float, float]:
    """Map rules coordinates (x, y, z) to Ursina world coordinates (x, y, z).

    Rules z is height and becomes Ursina's up axis. Rules y is depth and is
    flipped so W (y + 1) moves away from the camera.
    """
    x, y, z = cell
    return (
        x - (BOARD_WIDTH - 1) / 2,
        z + 0.5,
        (BOARD_DEPTH - 1) / 2 - y,
    )


def _make_cube(
    cell: Cell,
    kind: TetracubeKind,
    *,
    parent: Entity,
    scale: float,
) -> Entity:
    return Entity(
        parent=parent,
        model="cube",
        color=SHAPE_COLORS[kind],
        position=cell_to_world(cell),
        scale=(scale, scale, scale),
        shader=unlit_shader,
    )


def _sync_cubes(
    existing: dict[Cell, CubeEntity],
    desired: dict[Cell, TetracubeKind],
    *,
    parent: Entity,
    scale: float,
) -> None:
    for cell in list(existing):
        if cell not in desired:
            entity, _ = existing.pop(cell)
            destroy(entity)

    for cell, kind in desired.items():
        current = existing.get(cell)
        if current is None:
            entity = _make_cube(cell, kind, parent=parent, scale=scale)
            existing[cell] = (entity, kind)
        elif current[1] is not kind:
            current[0].color = SHAPE_COLORS[kind]
            existing[cell] = (current[0], kind)


class GameController(Entity):
    """Owns the Ursina entities and feeds input/time to a GameSession."""

    def __init__(self, session: GameSession) -> None:
        super().__init__(parent=scene)
        self.session = session
        self._locked_entities: dict[Cell, CubeEntity] = {}
        self._active_entities: dict[Cell, CubeEntity] = {}
        self._next_preview_kind: TetracubeKind | None = None
        self._held_preview_kind: TetracubeKind | None = None
        self._next_preview_cubes: list[Entity] = []
        self._held_preview_cubes: list[Entity] = []
        self._elapsed_ms = 0.0
        self._game_over_shown = False
        self._space_held = False
        self._build_board()
        self._build_hud()
        self._sync_visuals()

    def update(self) -> None:
        self.session.set_soft_drop(held_keys["left shift"] > 0)
        if not held_keys["space"]:
            self._space_held = False
        self._elapsed_ms += time.dt * 1000.0
        whole_ms = int(self._elapsed_ms)
        if whole_ms > 0:
            self._elapsed_ms -= whole_ms
            self.session.tick(whole_ms)
        self._next_preview_root.rotation_y += time.dt * 30.0
        self._hold_preview_root.rotation_y += time.dt * 30.0
        self._sync_visuals()

    def input(self, key: str) -> bool:
        if key == "a":
            self.session.move(-1, 0)
        elif key == "d":
            self.session.move(1, 0)
        elif key == "w":
            self.session.move(0, 1)
        elif key == "s":
            self.session.move(0, -1)
        elif key == "space":
            if not self._space_held:
                self._space_held = True
                self.session.hard_drop()
        elif key == "space up":
            self._space_held = False
        elif key == "space hold":
            return True
        elif key == "q":
            self.session.rotate(RotationAxis.Z, -1)
        elif key == "e":
            self.session.rotate(RotationAxis.Z, 1)
        elif key == "r":
            self.session.rotate(RotationAxis.X, -1)
        elif key == "f":
            self.session.rotate(RotationAxis.X, 1)
        elif key == "t":
            self.session.rotate(RotationAxis.Y, -1)
        elif key == "g":
            self.session.rotate(RotationAxis.Y, 1)
        elif key == "c":
            self.session.hold()
        else:
            return False
        self._sync_visuals()
        return True

    def _add_box(
        self,
        position: tuple[float, float, float],
        scale: tuple[float, float, float],
        box_color: object,
        *,
        name: str = "",
    ) -> Entity:
        return Entity(
            parent=self,
            model="cube",
            name=name,
            color=box_color,
            position=position,
            scale=scale,
            shader=unlit_shader,
        )

    def _build_board(self) -> None:
        width = float(BOARD_WIDTH)
        depth = float(BOARD_DEPTH)
        height = float(BOARD_HEIGHT)

        glass = color.rgba(0.38, 0.72, 1.0, 0.055)
        grid = color.rgba32(105, 185, 255, 70)
        frame = color.rgba32(145, 220, 255, 155)

        # Translucent panes give the frame a glass feel without hiding
        # interior cubes.
        self._add_box(
            (0, height / 2, -depth / 2),
            (width, height, 0.01),
            glass,
            name="back_glass",
        )
        self._add_box(
            (0, height / 2, depth / 2),
            (width, height, 0.01),
            glass,
            name="front_glass",
        )
        self._add_box(
            (-width / 2, height / 2, 0),
            (0.01, height, depth),
            glass,
            name="left_glass",
        )
        self._add_box(
            (width / 2, height / 2, 0),
            (0.01, height, depth),
            glass,
            name="right_glass",
        )
        self._add_box(
            (0, -0.01, 0),
            (width, 0.02, depth),
            color.rgba(0.38, 0.72, 1.0, 0.10),
            name="floor_glass",
        )

        # Glass frame: four corner posts plus top and bottom beams.
        for x in (-width / 2, width / 2):
            for z in (-depth / 2, depth / 2):
                self._add_box(
                    (x, height / 2, z),
                    (0.12, height + 0.12, 0.12),
                    frame,
                    name="frame_post",
                )
        for y in (0.0, height):
            for z in (-depth / 2, depth / 2):
                self._add_box(
                    (0, y, z),
                    (width + 0.12, 0.10, 0.10),
                    frame,
                    name="frame_beam",
                )
            for x in (-width / 2, width / 2):
                self._add_box(
                    (x, y, 0),
                    (0.10, 0.10, depth + 0.12),
                    frame,
                    name="frame_beam",
                )

        # Floor grid at every cell boundary.
        for i in range(BOARD_WIDTH + 1):
            x = -width / 2 + i
            self._add_box(
                (x, 0.012, 0),
                (0.025, 0.025, depth),
                grid,
                name="floor_grid",
            )
        for j in range(BOARD_DEPTH + 1):
            z = -depth / 2 + j
            self._add_box(
                (0, 0.012, z),
                (width, 0.025, 0.025),
                grid,
                name="floor_grid",
            )

        # Horizontal layer rings and vertical wall lines.
        for layer in range(1, BOARD_HEIGHT):
            for z in (-depth / 2, depth / 2):
                self._add_box(
                    (0, layer, z),
                    (width, 0.025, 0.025),
                    grid,
                    name="grid_ring",
                )
            for x in (-width / 2, width / 2):
                self._add_box(
                    (x, layer, 0),
                    (0.025, 0.025, depth),
                    grid,
                    name="grid_ring",
                )
        for i in range(1, BOARD_WIDTH):
            x = -width / 2 + i
            for z in (-depth / 2, depth / 2):
                self._add_box(
                    (x, height / 2, z),
                    (0.025, height, 0.025),
                    grid,
                    name="grid_wall",
                )
        for j in range(1, BOARD_DEPTH):
            z = -depth / 2 + j
            for x in (-width / 2, width / 2):
                self._add_box(
                    (x, height / 2, z),
                    (0.025, height, 0.025),
                    grid,
                    name="grid_wall",
                )

    def _build_hud(self) -> None:
        Text(
            text=(
                "A/D: left/right   W/S: forward/back   Q/E: yaw   "
                "R/F: roll   T/G: pitch\n"
                "LEFT SHIFT: soft drop   SPACE: hard drop   C: hold"
            ),
            parent=camera.ui,
            origin=(-0.5, 0.5),
            position=(-0.86, -0.45),
            scale=0.85,
            color=color.rgba32(190, 220, 255, 220),
        )
        self._next_preview_root = Entity(
            parent=self,
            position=NEXT_PREVIEW_POSITION,
            rotation=(0, 35, 0),
        )
        self._hold_preview_root = Entity(
            parent=self,
            position=HOLD_PREVIEW_POSITION,
            rotation=(0, 35, 0),
        )
        self._next_preview_label = Text(
            text="NEXT",
            parent=camera.ui,
            origin=(0, 0),
            position=(0.58, 0.40),
            scale=1.6,
            color=color.rgba32(190, 220, 255, 230),
        )
        self._hold_preview_label = Text(
            text="HOLD",
            parent=camera.ui,
            origin=(0, 0),
            position=(-0.68, 0.40),
            scale=1.6,
            color=color.rgba32(190, 220, 255, 230),
        )
        self._game_over_text = Text(
            text="TOP OUT",
            parent=camera.ui,
            origin=(0, 0),
            position=(0, 0.38),
            scale=3,
            color=color.rgba32(255, 100, 115, 255),
            enabled=False,
        )

    def _sync_preview(
        self,
        root: Entity,
        cubes: list[Entity],
        current_kind: TetracubeKind | None,
        desired_kind: TetracubeKind | None,
    ) -> TetracubeKind | None:
        if desired_kind == current_kind:
            return current_kind
        for entity in cubes:
            destroy(entity)
        cubes.clear()
        if desired_kind is None:
            return None
        cells = SHAPES[desired_kind]
        xs = [x for x, _, _ in cells]
        ys = [y for _, y, _ in cells]
        zs = [z for _, _, z in cells]
        cx = (min(xs) + max(xs)) / 2
        cy = (min(ys) + max(ys)) / 2
        cz = (min(zs) + max(zs)) / 2
        cube_scale = PREVIEW_SCALE * CELL_SCALE
        for x, y, z in cells:
            cubes.append(
                Entity(
                    parent=root,
                    model="cube",
                    color=SHAPE_COLORS[desired_kind],
                    position=(
                        (x - cx) * PREVIEW_SCALE,
                        (z - cz) * PREVIEW_SCALE,
                        -(y - cy) * PREVIEW_SCALE,
                    ),
                    scale=(cube_scale, cube_scale, cube_scale),
                    shader=unlit_shader,
                )
            )
        return desired_kind

    def _sync_visuals(self) -> None:
        snapshot = self.session.snapshot()
        if snapshot.game_over and not self._game_over_shown:
            self._game_over_text.enabled = True
            self._game_over_shown = True

        locked = {cube.cell: cube.kind for cube in snapshot.locked_cubes}
        _sync_cubes(
            self._locked_entities,
            locked,
            parent=self,
            scale=CELL_SCALE,
        )

        active_tetracube = snapshot.active_tetracube
        active = (
            {}
            if active_tetracube is None
            else {
                cell: active_tetracube.kind
                for cell in active_tetracube.cells
            }
        )
        _sync_cubes(
            self._active_entities,
            active,
            parent=self,
            scale=CELL_SCALE,
        )
        self._next_preview_kind = self._sync_preview(
            self._next_preview_root,
            self._next_preview_cubes,
            self._next_preview_kind,
            snapshot.next_kind,
        )
        self._held_preview_kind = self._sync_preview(
            self._hold_preview_root,
            self._held_preview_cubes,
            self._held_preview_kind,
            snapshot.held_kind,
        )
        self._next_preview_label.enabled = snapshot.next_kind is not None
        self._hold_preview_label.enabled = snapshot.held_kind is not None


def _configure_view() -> None:
    window.color = color.rgb32(7, 10, 19)
    camera.position = (9.0, 10.0, 15.5)
    # Ursina's Entity.look_at uses a shortest-arc rotation that can roll the
    # camera; Panda3D's look_at keeps the up axis upright.
    NodePath.look_at(
        camera,
        Point3(0, BOARD_HEIGHT / 2, 0),
        Vec3(0, 1, 0),
    )
    camera.fov = 75


def main() -> None:
    app = Ursina(
        title="Tetris3D",
        borderless=False,
        fullscreen=False,
        size=WINDOW_SIZE,
        vsync=True,
        development_mode=False,
        editor_ui_enabled=False,
    )
    _configure_view()
    GameController(GameSession())
    app.run()
