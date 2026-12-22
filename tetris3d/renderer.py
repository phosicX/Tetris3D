from __future__ import annotations

from collections.abc import Mapping

from panda3d.core import NodePath, Point3, Vec3
from ursina import (
    Button,
    Entity,
    InputField,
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

from tetris3d.rules.difficulty import Difficulty, FallSpeedCurve
from tetris3d.rules.game import (
    BOARD_DEPTH,
    BOARD_HEIGHT,
    BOARD_WIDTH,
    EndReason,
    GameSession,
    RotationAxis,
)
from tetris3d.rules.modes import (
    GameMode,
    TIME_LIMIT_ERROR,
    TIME_LIMIT_PRESETS_SECONDS,
    parse_time_limit_seconds,
    validate_time_limit_seconds,
)
from tetris3d.rules.shapes import SHAPES, Cell, TetracubeKind

WINDOW_SIZE = (1280, 720)
CELL_SCALE = 0.92
PREVIEW_SCALE = 0.6
PREVIEW_POSITION = (-6.5, 11.0, 0.0)
DIFFICULTY_OPTIONS: dict[Difficulty, tuple[str, str, float]] = {
    Difficulty.EASY: ("1", "EASY", 0.55),
    Difficulty.NORMAL: ("2", "NORMAL", 0.68),
    Difficulty.HARD: ("3", "HARD", 0.81),
}
DIFFICULTY_KEYS = {
    shortcut: difficulty
    for difficulty, (shortcut, _, _) in DIFFICULTY_OPTIONS.items()
}
DIFFICULTY_LABELS = {
    difficulty: label
    for difficulty, (_, label, _) in DIFFICULTY_OPTIONS.items()
}
_TIME_PRESET_BUTTON_LAYOUT = (
    ("4", 0.61, 0.075),
    ("5", 0.69, 0.075),
    ("6", 0.77, 0.075),
    ("7", 0.85, 0.075),
)
TIME_BUTTON_OPTIONS: tuple[
    tuple[int | None, str, str, float, float], ...
] = ((None, "0", "ENDLESS", 0.49, 0.12),) + tuple(
    (seconds, shortcut, f"{seconds}s", x_position, width)
    for seconds, (shortcut, x_position, width) in zip(
        TIME_LIMIT_PRESETS_SECONDS,
        _TIME_PRESET_BUTTON_LAYOUT,
        strict=True,
    )
)
TIME_KEYS = {
    shortcut: duration
    for duration, shortcut, _, _, _ in TIME_BUTTON_OPTIONS
}

SHAPE_COLORS = {
    TetracubeKind.I: color.rgba32(80, 220, 255),
    TetracubeKind.O: color.rgba32(255, 214, 70),
    TetracubeKind.T: color.rgba32(190, 110, 255),
    TetracubeKind.L: color.rgba32(255, 150, 70),
    TetracubeKind.S: color.rgba32(110, 225, 125),
    TetracubeKind.W: color.rgba32(100, 145, 255),
    TetracubeKind.V: color.rgba32(255, 105, 125),
    TetracubeKind.REVERSED_V: color.rgba32(70, 205, 185),
}

type CubeEntity = tuple[Entity, TetracubeKind]


def _format_clock(total_seconds: int) -> str:
    minutes, seconds = divmod(max(0, total_seconds), 60)
    return f"{minutes:02d}:{seconds:02d}"


def _format_countdown(remaining_ms: int) -> str:
    return _format_clock((max(0, remaining_ms) + 999) // 1000)


def _format_elapsed(elapsed_ms: int) -> str:
    return _format_clock(max(0, elapsed_ms) // 1000)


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

    def __init__(
        self,
        session: GameSession,
        *,
        difficulty_curves: Mapping[Difficulty, FallSpeedCurve] | None = None,
    ) -> None:
        super().__init__(parent=scene)
        self.session = session
        self._difficulty_curves = difficulty_curves
        snapshot = session.snapshot()
        self._selected_mode = snapshot.mode
        self._selected_duration_seconds = snapshot.duration_seconds
        self._locked_entities: dict[Cell, CubeEntity] = {}
        self._active_entities: dict[Cell, CubeEntity] = {}
        self._difficulty_buttons: dict[Difficulty, Button] = {}
        self._time_buttons: dict[int | None, Button] = {}
        self._preview_kind: TetracubeKind | None = None
        self._preview_cubes: list[Entity] = []
        self._elapsed_ms = 0.0
        self._game_over_shown = False
        self._space_held = False
        self._shown_difficulty: Difficulty | None = None
        self._shown_time_choice: tuple[GameMode, int | None] | None = None
        self._custom_input_was_running = False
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
        self._sync_visuals()

    def input(self, key: str) -> bool:
        if self._custom_time_input.active:
            if key == "escape":
                self._cancel_custom_time_input()
                return True
            return False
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
        elif key in DIFFICULTY_KEYS:
            self.select_difficulty(DIFFICULTY_KEYS[key])
        elif key in TIME_KEYS:
            self.select_time_limit(TIME_KEYS[key])
        elif key == "8":
            self._focus_custom_time_input()
        elif key in ("p", "escape"):
            self.session.toggle_pause()
        else:
            return False
        self._sync_visuals()
        return True

    def select_difficulty(self, difficulty: Difficulty) -> None:
        """Start a fresh game at ``difficulty`` in the selected mode."""
        self._start_game(
            difficulty=difficulty,
            mode=self._selected_mode,
            duration_seconds=self._selected_duration_seconds,
        )

    def select_time_limit(self, duration_seconds: int | None) -> None:
        """Start a fresh endless or timed game with the selected duration."""
        if duration_seconds is None:
            mode = GameMode.ENDLESS
        else:
            duration_seconds = validate_time_limit_seconds(duration_seconds)
            mode = GameMode.TIMED
        self._start_game(
            difficulty=self.session.snapshot().difficulty,
            mode=mode,
            duration_seconds=duration_seconds,
        )

    def _start_game(
        self,
        *,
        difficulty: Difficulty,
        mode: GameMode,
        duration_seconds: int | None,
    ) -> None:
        self.session = GameSession(
            difficulty=difficulty,
            difficulty_curves=self._difficulty_curves,
            mode=mode,
            duration_seconds=duration_seconds,
        )
        self._selected_mode = mode
        self._selected_duration_seconds = duration_seconds
        self._elapsed_ms = 0.0
        self._space_held = False
        self._game_over_shown = False
        self._game_over_text.enabled = False
        self._paused_text.enabled = False
        self._custom_time_input.active = False
        self._time_error_text.enabled = False
        self._custom_input_was_running = False
        self._sync_visuals()

    def _focus_custom_time_input(self) -> None:
        snapshot = self.session.snapshot()
        if not snapshot.paused and not snapshot.game_over:
            self._custom_input_was_running = True
            self.session.pause()
        elif snapshot.game_over:
            self._custom_input_was_running = False
        self._custom_time_input.active = True
        self._time_error_text.enabled = False
        self._sync_visuals()

    def _cancel_custom_time_input(self) -> None:
        self._close_custom_time_input(show_error=False)

    def _close_custom_time_input(self, *, show_error: bool) -> None:
        self._custom_time_input.active = False
        self._time_error_text.enabled = show_error
        if self._custom_input_was_running:
            self.session.resume()
        self._custom_input_was_running = False
        self._sync_visuals()

    def _submit_custom_time_input(self) -> None:
        try:
            seconds = parse_time_limit_seconds(self._custom_time_input.text)
        except ValueError as error:
            self._time_error_text.text = str(error)
            self._close_custom_time_input(show_error=True)
            return
        self._start_game(
            difficulty=self.session.snapshot().difficulty,
            mode=GameMode.TIMED,
            duration_seconds=seconds,
        )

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
                "R/F: pitch   T/G: roll\n"
                "LEFT SHIFT: soft drop   SPACE: hard drop   C: hold   "
                "P/ESC: pause\n"
                "1/2/3: difficulty   0: endless   4-7: timed   8: custom"
            ),
            parent=camera.ui,
            origin=(-0.5, 0.5),
            position=(-0.86, -0.43),
            scale=0.78,
            color=color.rgba32(190, 220, 255, 220),
        )
        self._stats_text = Text(
            text="",
            parent=camera.ui,
            origin=(-0.5, 0.5),
            position=(-0.86, 0.45),
            scale=1.35,
            color=color.rgba32(220, 238, 255, 240),
        )
        self._build_time_controls()
        self._build_difficulty_buttons()
        self._preview_root = Entity(
            parent=self,
            position=PREVIEW_POSITION,
            rotation=(0, 35, 0),
        )
        self._preview_label = Text(
            text="PREVIEW",
            parent=camera.ui,
            origin=(0, 0),
            position=(0.58, 0.40),
            scale=1.6,
            color=color.rgba32(190, 220, 255, 230),
        )
        self._game_over_text = Text(
            text="TOP OUT",
            parent=camera.ui,
            origin=(0, 0),
            position=(0, 0.38),
            scale=2.5,
            color=color.rgba32(255, 100, 115, 255),
            enabled=False,
        )
        self._paused_text = Text(
            text="PAUSED",
            parent=camera.ui,
            origin=(0, 0),
            position=(0, 0.05),
            scale=3,
            color=color.rgba32(255, 214, 110, 255),
            enabled=False,
        )

    def _build_time_controls(self) -> None:
        for duration, _, label, x_position, width in TIME_BUTTON_OPTIONS:
            self._time_buttons[duration] = Button(
                text=label,
                parent=camera.ui,
                scale=(width, 0.038),
                position=(x_position, -0.325),
                color=color.rgba32(25, 46, 72, 220),
                highlight_color=color.rgba32(55, 100, 150, 240),
                text_color=color.rgba32(210, 232, 255, 240),
                text_size=0.65,
                on_click=lambda selected=duration: self.select_time_limit(
                    selected
                ),
            )

        Text(
            text="CUSTOM SEC",
            parent=camera.ui,
            origin=(-0.5, 0),
            position=(0.455, -0.268),
            scale=0.75,
            color=color.rgba32(190, 220, 255, 230),
        )
        self._custom_time_input = InputField(
            default_value="",
            character_limit=8,
            parent=camera.ui,
            scale=(0.115, 0.042),
            position=(0.68, -0.268),
            color=color.rgba32(25, 46, 72, 230),
            text_color=color.rgba32(220, 238, 255, 240),
            on_click=lambda: self._focus_custom_time_input(),
        )
        self._custom_time_input.submit_on = ["enter"]
        self._custom_time_input.on_submit = self._submit_custom_time_input
        self._custom_start_button = Button(
            text="START",
            parent=camera.ui,
            scale=(0.085, 0.042),
            position=(0.81, -0.268),
            color=color.rgba32(25, 46, 72, 220),
            highlight_color=color.rgba32(55, 100, 150, 240),
            text_color=color.rgba32(210, 232, 255, 240),
            text_size=0.65,
            on_click=self._submit_custom_time_input,
        )
        self._time_error_text = Text(
            text=TIME_LIMIT_ERROR,
            parent=camera.ui,
            origin=(-0.5, 0.5),
            position=(0.40, -0.228),
            scale=0.7,
            color=color.rgba32(255, 125, 135, 255),
            enabled=False,
        )

    def _sync_time_buttons(
        self, mode: GameMode, duration_seconds: int | None
    ) -> None:
        selection = (mode, duration_seconds)
        if self._shown_time_choice == selection:
            return
        for button_duration, button in self._time_buttons.items():
            selected = (
                button_duration is None
                if mode is GameMode.ENDLESS
                else button_duration == duration_seconds
            )
            button.color = (
                color.rgba32(70, 140, 210, 235)
                if selected
                else color.rgba32(25, 46, 72, 220)
            )
        self._shown_time_choice = selection

    def _build_difficulty_buttons(self) -> None:
        for difficulty, (_, label, x_position) in DIFFICULTY_OPTIONS.items():
            self._difficulty_buttons[difficulty] = Button(
                text=label,
                parent=camera.ui,
                scale=(0.11, 0.045),
                position=(x_position, -0.39),
                color=color.rgba32(25, 46, 72, 220),
                highlight_color=color.rgba32(55, 100, 150, 240),
                text_color=color.rgba32(210, 232, 255, 240),
                text_size=0.75,
                on_click=lambda selected=difficulty: self.select_difficulty(
                    selected
                ),
            )

    def _sync_difficulty_buttons(self, difficulty: Difficulty) -> None:
        if self._shown_difficulty == difficulty:
            return
        for button_difficulty, button in self._difficulty_buttons.items():
            button.color = (
                color.rgba32(70, 140, 210, 235)
                if button_difficulty == difficulty
                else color.rgba32(25, 46, 72, 220)
            )
        self._shown_difficulty = difficulty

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
        if snapshot.mode is GameMode.TIMED:
            clock_line = (
                f"TIME LEFT  "
                f"{_format_countdown(snapshot.remaining_time_ms or 0)}"
            )
        else:
            clock_line = f"ELAPSED  {_format_elapsed(snapshot.elapsed_time_ms)}"
        self._stats_text.text = (
            f"SCORE  {snapshot.score}\n"
            f"LEVEL  {snapshot.level}\n"
            f"LAYERS {snapshot.total_cleared_layers}\n"
            f"COMBO  x{snapshot.combo}   +{snapshot.combo_bonus}\n"
            f"{clock_line}\n"
            f"DIFFICULTY  {DIFFICULTY_LABELS[snapshot.difficulty]}"
        )
        self._sync_difficulty_buttons(snapshot.difficulty)
        self._sync_time_buttons(
            snapshot.mode, snapshot.duration_seconds
        )
        self._paused_text.enabled = snapshot.paused
        if snapshot.game_over and not self._game_over_shown:
            title = (
                "TIME UP"
                if snapshot.end_reason is EndReason.TIME_UP
                else "TOP OUT"
            )
            self._game_over_text.text = f"{title}\nSCORE {snapshot.score}"
            self._game_over_text.enabled = True
            self._game_over_shown = True
        elif not snapshot.game_over and self._game_over_shown:
            self._game_over_text.enabled = False
            self._game_over_shown = False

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
        self._preview_kind = self._sync_preview(
            self._preview_root,
            self._preview_cubes,
            self._preview_kind,
            snapshot.next_kind,
        )
        self._preview_label.enabled = snapshot.next_kind is not None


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
