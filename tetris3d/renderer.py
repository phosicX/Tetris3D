from __future__ import annotations

import math
import os
import random
import tkinter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from tkinter import filedialog, messagebox

from panda3d.core import NodePath, Point3, Vec3
from ursina import (
    Audio,
    Button,
    Entity,
    InputField,
    Text,
    Ursina,
    application,
    camera,
    color,
    destroy,
    held_keys,
    mouse,
    scene,
    time,
    window,
)
from ursina.shaders import unlit_shader

from tetris3d.audio import SOUND_DIRECTORY_NAME, write_sound_files
from tetris3d.camera import (
    DEFAULT_SENSITIVITY,
    MAX_SENSITIVITY,
    MIN_SENSITIVITY,
    BoardFace,
    CameraRig,
    HorizontalViewDirection,
    camera_relative_moves,
    face_forward_world,
    face_right_world,
    facing_face,
)
from tetris3d.rules.difficulty import Difficulty, FallSpeedCurve
from tetris3d.rules.game import (
    BOARD_DEPTH,
    BOARD_HEIGHT,
    BOARD_WIDTH,
    EndReason,
    GameEvent,
    GameEventKind,
    GameSession,
    GameSnapshot,
    RotationAxis,
)
from tetris3d.rules.modes import (
    GameMode,
    MAX_TIME_LIMIT_SECONDS,
    MIN_TIME_LIMIT_SECONDS,
    TIME_LIMIT_PRESETS_SECONDS,
    parse_time_limit_seconds,
)
from tetris3d.rules.save import (
    ALL_COMBINATIONS,
    DEFAULT_KEY_BINDINGS,
    DEFAULT_MASTER_VOLUME,
    MAX_MASTER_VOLUME,
    MIN_MASTER_VOLUME,
    GameRecord,
    KeyBindingConflictError,
    SaveError,
    SaveStore,
    ScoreEntry,
    combination_id,
    default_save_path,
)
from tetris3d.rules.shapes import SHAPES, Cell, TetracubeKind

WINDOW_SIZE = (1280, 720)
CELL_SCALE = 0.92
PREVIEW_SCALE = 0.6
PREVIEW_DEPTH = 14.0
PREVIEW_SCREEN_POSITION = (0.62, 0.62)
CAMERA_TARGET = (0.0, BOARD_HEIGHT / 2.0, 0.0)
CAMERA_BASE_POSITION = (9.0, 10.0, 15.5)
CAMERA_FOV = 75
CJK_FONT_CANDIDATES = (
    "simhei.ttf",
    "msyh.ttc",
    "msyhbd.ttc",
    "simsun.ttc",
)

BUTTON_COLOR = color.rgba32(25, 46, 72, 230)
BUTTON_ACTIVE_COLOR = color.rgba32(70, 140, 210, 240)
BUTTON_HOVER_COLOR = color.rgba32(55, 100, 150, 250)
BUTTON_TEXT_COLOR = color.rgba32(220, 238, 255, 245)
TEXT_COLOR = color.rgba32(220, 238, 255, 240)
MUTED_TEXT_COLOR = color.rgba32(170, 200, 230, 225)
ACCENT_COLOR = color.rgba32(115, 205, 255, 255)
WARNING_COLOR = color.rgba32(255, 125, 135, 255)
PAUSE_COLOR = color.rgba32(255, 214, 110, 255)
SETTINGS_CARD_BORDER_COLOR = color.rgba32(70, 140, 210, 110)
SETTINGS_CARD_COLOR = color.rgba32(12, 27, 48, 252)
SETTINGS_TAB_STRIP_COLOR = color.rgba32(16, 34, 58, 230)
SETTINGS_DIVIDER_COLOR = color.rgba32(85, 155, 225, 70)
SETTINGS_COLUMN_DIVIDER_COLOR = color.rgba32(85, 155, 225, 55)
FACE_GLASS_COLOR = color.rgba(0.38, 0.72, 1.0, 0.055)
FACE_GLASS_HIGHLIGHT_COLOR = color.rgba(0.62, 0.88, 1.0, 0.2)
FRAME_COLOR = color.rgba32(145, 220, 255, 155)
FRAME_HIGHLIGHT_COLOR = color.rgba32(225, 248, 255, 255)
FORWARD_ARROW_COLOR = color.rgba32(255, 224, 120, 255)

DIFFICULTY_LABELS = {
    Difficulty.EASY: "简单",
    Difficulty.NORMAL: "普通",
    Difficulty.HARD: "困难",
}
DIFFICULTY_BUTTONS = (
    (Difficulty.EASY, "1", -0.18),
    (Difficulty.NORMAL, "2", 0.0),
    (Difficulty.HARD, "3", 0.18),
)
MODE_LABELS = {
    GameMode.ENDLESS: "无尽模式",
    GameMode.TIMED: "限时模式",
}
MODE_BUTTONS = (
    (GameMode.ENDLESS, "0", -0.11),
    (GameMode.TIMED, "9", 0.11),
)
END_REASON_LABELS = {
    EndReason.TOP_OUT: "顶出",
    EndReason.TIME_UP: "时间到",
}
TETRACUBE_LABELS = {
    TetracubeKind.I: "I 型",
    TetracubeKind.O: "O 型",
    TetracubeKind.T: "T 型",
    TetracubeKind.L: "L 型",
    TetracubeKind.S: "S 型",
    TetracubeKind.W: "W 型",
    TetracubeKind.V: "V 型",
    TetracubeKind.REVERSED_V: "反 V 型",
}
ACTION_LABELS = {
    "move_left": "左移",
    "move_right": "右移",
    "move_forward": "前移",
    "move_backward": "后移",
    "rotate_z_negative": "绕竖轴 -90°",
    "rotate_z_positive": "绕竖轴 +90°",
    "rotate_x_negative": "绕左右轴 -90°",
    "rotate_x_positive": "绕左右轴 +90°",
    "rotate_y_negative": "绕前后轴 -90°",
    "rotate_y_positive": "绕前后轴 +90°",
    "soft_drop": "软降",
    "hard_drop": "硬降",
    "hold": "暂存",
    "pause": "暂停",
    "orbit_left": "视角左转",
    "orbit_right": "视角右转",
    "pitch_up": "视角上仰",
    "pitch_down": "视角下俯",
    "zoom_in": "视角放大",
    "zoom_out": "视角缩小",
}
HORIZONTAL_VIEW_DIRECTION_LABELS = {
    HorizontalViewDirection.FOLLOW_MOUSE: "跟随鼠标",
    HorizontalViewDirection.DRAG_SCENE: "拖拽场景",
}
KEY_DISPLAY_LABELS = {
    "left shift": "左 Shift",
    "right shift": "右 Shift",
    "left control": "左 Ctrl",
    "right control": "右 Ctrl",
    "left alt": "左 Alt",
    "right alt": "右 Alt",
    "space": "空格",
    "left arrow": "←",
    "right arrow": "→",
    "up arrow": "↑",
    "down arrow": "↓",
    "page up": "PageUp",
    "page down": "PageDown",
    "escape": "Esc",
    "enter": "Enter",
    "tab": "Tab",
    "backspace": "退格",
}
ROTATION_ACTIONS = {
    "rotate_z_negative": (RotationAxis.Z, -1),
    "rotate_z_positive": (RotationAxis.Z, 1),
    "rotate_x_negative": (RotationAxis.X, -1),
    "rotate_x_positive": (RotationAxis.X, 1),
    "rotate_y_negative": (RotationAxis.Y, -1),
    "rotate_y_positive": (RotationAxis.Y, 1),
}
CAMERA_ACTIONS = frozenset(
    {
        "orbit_left",
        "orbit_right",
        "pitch_up",
        "pitch_down",
        "zoom_in",
        "zoom_out",
    }
)
SENSITIVITY_STEP = 0.1
VOLUME_STEP = 0.05
PRESET_OPTIONS = tuple(
    zip(
        TIME_LIMIT_PRESETS_SECONDS,
        ("4", "5", "6", "7"),
        (-0.27, -0.09, 0.09, 0.27),
        strict=True,
    )
)
CUSTOM_TIME_ERROR = (
    f"时长必须是 {MIN_TIME_LIMIT_SECONDS} 到 "
    f"{MAX_TIME_LIMIT_SECONDS} 之间的整数秒"
)
CUSTOM_TIME_HINT = (
    f"{MIN_TIME_LIMIT_SECONDS}-{MAX_TIME_LIMIT_SECONDS} 的整数"
)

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

GHOST_SCALE = CELL_SCALE * 0.86
GHOST_COLORS = {
    kind: color.rgba(base.r, base.g, base.b, 0.34)
    for kind, base in SHAPE_COLORS.items()
}
LAYER_FLASH_RGB = (205, 240, 255)
LAYER_FLASH_PEAK_ALPHA = 170
LAYER_FLASH_DURATION = 0.32
PARTICLES_PER_LAYER = 26
PARTICLE_GRAVITY = 9.0
PARTICLE_MAX_DT = 0.05
PARTICLE_RGBS = tuple(
    (
        int(round(base.r * 255)),
        int(round(base.g * 255)),
        int(round(base.b * 255)),
    )
    for base in SHAPE_COLORS.values()
)

type CubeEntity = tuple[Entity, TetracubeKind]


@dataclass
class _FlashEffect:
    entity: Entity
    elapsed: float
    duration: float
    rgb: tuple[int, int, int]
    peak_alpha: int


@dataclass
class _ParticleEffect:
    entity: Entity
    velocity: tuple[float, float, float]
    age: float
    lifetime: float
    base_scale: float
    rgb: tuple[int, int, int]


class _View(StrEnum):
    MAIN_MENU = "main_menu"
    SETUP = "setup"
    SETTINGS = "settings"
    PLAYING = "playing"
    PAUSED = "paused"
    PAUSE_SETTINGS = "pause_settings"
    RESULT = "result"
    LEADERBOARD = "leaderboard"


class _SettingsPage(StrEnum):
    GENERAL = "general"
    CONTROLS = "controls"


_IN_GAME_VIEWS = (
    _View.PLAYING,
    _View.PAUSED,
    _View.PAUSE_SETTINGS,
)
WHEEL_ZOOM_DIRECTIONS = {
    "scroll up": 1.0,
    "scroll down": -1.0,
    "wheel_up": 1.0,
    "wheel_down": -1.0,
}


def _display_key(key: str) -> str:
    label = KEY_DISPLAY_LABELS.get(key)
    if label is not None:
        return label
    return key.upper() if len(key) == 1 else key


def _action_label(action: str) -> str:
    return ACTION_LABELS.get(action, action)


def _is_key_release(key: str) -> bool:
    # "page up" is itself a key name; only an appended " up" marks release.
    return key.endswith(" up") and key != "page up"


def _configure_fonts() -> None:
    windows_fonts = (
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    )
    for font_name in CJK_FONT_CANDIDATES:
        if (windows_fonts / font_name).exists():
            application.fonts_folder = windows_fonts
            Text.default_font = font_name
            return
    print(
        "Tetris3D: 未找到可用的简体中文字体；请安装 "
        + "、".join(CJK_FONT_CANDIDATES)
    )


def _format_clock(total_seconds: int) -> str:
    minutes, seconds = divmod(max(0, total_seconds), 60)
    return f"{minutes:02d}:{seconds:02d}"


def _format_countdown(remaining_ms: int) -> str:
    return _format_clock((max(0, remaining_ms) + 999) // 1000)


def _format_elapsed(elapsed_ms: int) -> str:
    return _format_clock(max(0, elapsed_ms) // 1000)


def _format_save_date(value: str) -> str:
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return value
    return moment.strftime("%Y-%m-%d %H:%M")


def _format_leaderboard_entry(rank: int, entry: ScoreEntry) -> str:
    return (
        f"{rank}.  {entry.score:,} 分   "
        f"消层 {entry.cleared_layers}   "
        f"存活 {_format_elapsed(entry.survival_time_ms)}   "
        f"{_format_save_date(entry.date)}"
    )


def _dialog_root() -> tkinter.Tk:
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    root.update()
    return root


def _choose_import_file(start_dir: Path) -> Path | None:
    root = _dialog_root()
    try:
        selected = filedialog.askopenfilename(
            parent=root,
            title="选择要导入的存档",
            initialdir=str(start_dir),
            filetypes=(("JSON 存档", "*.json"), ("所有文件", "*.*")),
        )
    finally:
        root.destroy()
    return Path(selected) if selected else None


def _choose_export_file(start_dir: Path, initial_name: str) -> Path | None:
    root = _dialog_root()
    try:
        selected = filedialog.asksaveasfilename(
            parent=root,
            title="导出存档",
            initialdir=str(start_dir),
            initialfile=initial_name,
            defaultextension=".json",
            filetypes=(("JSON 存档", "*.json"), ("所有文件", "*.*")),
            confirmoverwrite=True,
        )
    finally:
        root.destroy()
    return Path(selected) if selected else None


def _confirm_import_overwrite(save_path: Path) -> bool:
    root = _dialog_root()
    try:
        confirmed = messagebox.askyesno(
            parent=root,
            title="确认导入存档",
            message=(
                "导入将覆盖当前存档中的设置、键位、排行榜与统计。\n\n"
                f"要从以下文件导入吗？\n{save_path}\n\n"
                "此操作无法撤销。"
            ),
            icon="warning",
            default="no",
        )
    finally:
        root.destroy()
    return bool(confirmed)


def _show_error(title: str, message: str) -> None:
    root = _dialog_root()
    try:
        messagebox.showerror(parent=root, title=title, message=message)
    finally:
        root.destroy()


def _make_camera_rig(
    sensitivity: float = DEFAULT_SENSITIVITY,
) -> CameraRig:
    dx = CAMERA_BASE_POSITION[0] - CAMERA_TARGET[0]
    dy = CAMERA_BASE_POSITION[1] - CAMERA_TARGET[1]
    dz = CAMERA_BASE_POSITION[2] - CAMERA_TARGET[2]
    horizontal = math.hypot(dx, dz)
    return CameraRig(
        target=CAMERA_TARGET,
        distance=math.sqrt(dx * dx + dy * dy + dz * dz),
        yaw=math.degrees(math.atan2(dx, dz)),
        pitch=math.degrees(math.atan2(dy, horizontal)),
        sensitivity=sensitivity,
    )


def _apply_camera_rig(rig: CameraRig) -> None:
    camera.position = rig.camera_position()
    # Ursina's Entity.look_at uses a shortest-arc rotation that can roll the
    # camera; Panda3D's look_at keeps the up axis upright.
    NodePath.look_at(
        camera,
        Point3(*rig.target),
        Vec3(0, 1, 0),
    )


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
    *,
    parent: Entity,
    scale: float,
    cube_color: object,
) -> Entity:
    return Entity(
        parent=parent,
        model="cube",
        color=cube_color,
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
    colors: Mapping[TetracubeKind, object] = SHAPE_COLORS,
) -> None:
    for cell in list(existing):
        if cell not in desired:
            entity, _ = existing.pop(cell)
            destroy(entity)

    for cell, kind in desired.items():
        current = existing.get(cell)
        if current is None:
            entity = _make_cube(
                cell,
                parent=parent,
                scale=scale,
                cube_color=colors[kind],
            )
            existing[cell] = (entity, kind)
        elif current[1] is not kind:
            current[0].color = colors[kind]
            existing[cell] = (current[0], kind)


class GameController(Entity):
    """Owns the Ursina entities and drives the full Chinese game flow."""

    def __init__(
        self,
        session: GameSession | None = None,
        *,
        difficulty_curves: Mapping[Difficulty, FallSpeedCurve] | None = None,
        mouse_sensitivity: float | None = None,
        save_store: SaveStore | None = None,
    ) -> None:
        _configure_fonts()
        super().__init__(parent=scene)
        self.session = session or GameSession()
        self.session.drain_events()  # Ignore history of an injected session.
        self._save_store = save_store or SaveStore()
        self._key_bindings = self._save_store.key_bindings
        self._actions_by_key = {
            key: action for action, key in self._key_bindings.items()
        }
        self._fullscreen_applied = False
        self._result_recorded = False
        self._difficulty_curves = difficulty_curves
        self._camera_rig = _make_camera_rig(self._stored_sensitivity())
        self._camera_rig.horizontal_view_direction = (
            self._stored_horizontal_view_direction()
        )
        snapshot = self.session.snapshot()
        self._pending_difficulty = snapshot.difficulty
        self._pending_mode = snapshot.mode
        self._pending_duration_seconds: int | None = (
            snapshot.duration_seconds
            if snapshot.duration_seconds is not None
            else TIME_LIMIT_PRESETS_SECONDS[0]
        )
        self._view = _View.MAIN_MENU
        self._facing_face: BoardFace | None = None
        self._locked_entities: dict[Cell, CubeEntity] = {}
        self._active_entities: dict[Cell, CubeEntity] = {}
        self._ghost_entities: dict[Cell, CubeEntity] = {}
        self._flash_effects: list[_FlashEffect] = []
        self._particle_effects: list[_ParticleEffect] = []
        self._sound_files: dict[GameEventKind, Path] = {}
        self._audio_unavailable = False
        self._difficulty_buttons: dict[Difficulty, Button] = {}
        self._mode_buttons: dict[GameMode, Button] = {}
        self._preset_buttons: dict[int, Button] = {}
        self._setting_toggle_buttons: dict[str, Button] = {}
        self._setting_value_texts: dict[str, Text] = {}
        self._binding_buttons: dict[str, Button] = {}
        self._settings_tab_buttons: dict[_SettingsPage, Button] = {}
        self._settings_page = _SettingsPage.GENERAL
        self._settings_return_view = _View.MAIN_MENU
        self._rebinding_action: str | None = None
        self._preview_kind: TetracubeKind | None = None
        self._preview_cubes: list[Entity] = []
        self._elapsed_ms = 0.0
        self._hard_drop_held = False
        self._build_board()
        self._build_hud()
        self._build_main_menu()
        self._build_setup_panel()
        self._build_pause_panel()
        self._build_settings_panel()
        self._build_result_panel()
        self._build_leaderboard_panel()
        self._prepare_sounds()
        self._set_view(_View.MAIN_MENU)
        self._refresh_setup_controls()
        self._apply_runtime_settings()
        if mouse_sensitivity is not None:
            self._camera_rig.sensitivity = mouse_sensitivity

    def update(self) -> None:
        if not held_keys[self._key_bindings["hard_drop"]]:
            self._hard_drop_held = False
        self._update_camera()
        self._update_effects(time.dt)
        if self._view is not _View.PLAYING:
            return
        self.session.set_soft_drop(
            held_keys[self._key_bindings["soft_drop"]] > 0
        )
        self._elapsed_ms += time.dt * 1000.0
        whole_ms = int(self._elapsed_ms)
        if whole_ms > 0:
            self._elapsed_ms -= whole_ms
            self.session.tick(whole_ms)
        self._refresh_view()

    def _camera_controls_enabled(self) -> bool:
        return self._view in _IN_GAME_VIEWS

    def _stored_sensitivity(self) -> float:
        return float(self._save_store.settings["mouse_sensitivity"])

    def _stored_horizontal_view_direction(self) -> HorizontalViewDirection:
        return HorizontalViewDirection(
            str(self._save_store.settings["horizontal_view_direction"])
        )

    @staticmethod
    def _held_direction(positive: str, negative: str) -> float:
        return (1.0 if held_keys[positive] > 0 else 0.0) - (
            1.0 if held_keys[negative] > 0 else 0.0
        )

    def _update_camera(self) -> None:
        if self._camera_controls_enabled():
            # The mouse stays visible and uncaptured; only right-button drags
            # orbit the view.
            if mouse.right:
                self._camera_rig.orbit_from_mouse(
                    mouse.velocity.x,
                    mouse.velocity.y * window.aspect_ratio,
                )
            self._camera_rig.orbit_from_keyboard(
                time.dt,
                self._held_direction(
                    self._key_bindings["orbit_right"],
                    self._key_bindings["orbit_left"],
                ),
                self._held_direction(
                    self._key_bindings["pitch_up"],
                    self._key_bindings["pitch_down"],
                ),
            )
            self._camera_rig.zoom_from_keyboard(
                time.dt,
                self._held_direction(
                    self._key_bindings["zoom_in"],
                    self._key_bindings["zoom_out"],
                ),
            )
        self._apply_camera()

    def _apply_camera(self) -> None:
        _apply_camera_rig(self._camera_rig)
        self._position_preview()
        self._refresh_forward_indicator()

    def _position_preview(self) -> None:
        half_width = PREVIEW_DEPTH * math.tan(
            math.radians(camera.fov) / 2.0
        )
        half_height = half_width / window.aspect_ratio
        self._preview_root.position = (
            PREVIEW_SCREEN_POSITION[0] * half_width,
            PREVIEW_SCREEN_POSITION[1] * half_height,
            PREVIEW_DEPTH,
        )

    def input(self, key: str) -> bool:
        if self._custom_time_input.active:
            if key == "escape":
                self._cancel_custom_time_input()
                return True
            return False

        zoom_direction = WHEEL_ZOOM_DIRECTIONS.get(key)
        if self._camera_controls_enabled() and zoom_direction is not None:
            self._camera_rig.zoom_from_wheel(zoom_direction)
            self._apply_camera()
            return True

        if self._view is _View.MAIN_MENU:
            if key in ("enter", "space"):
                self._open_setup_screen()
            elif key == "l":
                self._open_leaderboard()
            elif key == "i":
                self._import_save_from_dialog()
            elif key == "o":
                self._export_save_to_dialog()
            else:
                return False
        elif self._view is _View.SETUP:
            if not self._handle_setup_key(key):
                return False
        elif self._view is _View.PLAYING:
            if not self._handle_gameplay_key(key):
                return False
        elif self._view is _View.PAUSED:
            if key in (self._key_bindings["pause"], "escape"):
                self._resume_game()
            else:
                return False
        elif self._view in (_View.SETTINGS, _View.PAUSE_SETTINGS):
            if not self._handle_settings_key(key):
                return False
        elif self._view is _View.RESULT:
            if key in ("enter", "space"):
                self._restart_current_game()
            elif key == "escape":
                self._return_to_main_menu()
            else:
                return False
        elif self._view is _View.LEADERBOARD:
            if key in ("escape", "enter", "space"):
                self._return_to_main_menu()
            else:
                return False
        self._refresh_view()
        return True

    def _handle_setup_key(self, key: str) -> bool:
        for difficulty, shortcut, _ in DIFFICULTY_BUTTONS:
            if key == shortcut:
                self._select_pending_difficulty(difficulty)
                return True
        if key == "0":
            self._select_pending_mode(GameMode.ENDLESS)
        elif key == "9":
            self._select_pending_mode(GameMode.TIMED)
        elif key in ("4", "5", "6", "7"):
            for seconds, shortcut, _ in PRESET_OPTIONS:
                if key == shortcut:
                    self._select_pending_preset(seconds)
                    break
        elif key == "8":
            self._focus_custom_time_input()
        elif key == "enter":
            self._start_from_setup()
        elif key == "escape":
            self._return_to_main_menu()
        else:
            return False
        return True

    def _handle_gameplay_key(self, key: str) -> bool:
        if key == "escape":
            return self._pause_session()
        hard_drop_key = self._key_bindings["hard_drop"]
        if key == f"{hard_drop_key} up":
            self._hard_drop_held = False
            return True
        if key == hard_drop_key:
            if not self._hard_drop_held:
                self._hard_drop_held = True
                self.session.hard_drop()
            return True
        action = self._actions_by_key.get(key)
        if action is None:
            return False
        movement = camera_relative_moves(self._camera_rig.yaw)
        if action in movement:
            dx, dy = movement[action]
            self.session.move(dx, dy)
        elif action in ROTATION_ACTIONS:
            axis, direction = ROTATION_ACTIONS[action]
            self.session.rotate(axis, direction)
        elif action == "hold":
            self.session.hold()
        elif action == "pause":
            return self._pause_session()
        elif action == "soft_drop":
            pass
        elif action in CAMERA_ACTIONS:
            return False
        else:
            return False
        return True

    def _pause_session(self) -> bool:
        if self.session.pause():
            self._set_view(_View.PAUSED)
        return True

    def _make_button(
        self,
        parent: Entity,
        text: str,
        position: tuple[float, float],
        scale: tuple[float, float],
        on_click: Callable[[], None],
        *,
        text_size: float = 1.0,
    ) -> Button:
        return Button(
            text=text,
            parent=parent,
            position=position,
            scale=scale,
            color=BUTTON_COLOR,
            highlight_color=BUTTON_HOVER_COLOR,
            text_color=BUTTON_TEXT_COLOR,
            text_size=text_size,
            on_click=on_click,
        )

    def _make_panel(self, alpha: int) -> Entity:
        panel = Entity(parent=camera.ui, enabled=False)
        Entity(
            parent=panel,
            model="quad",
            scale=(2, 1),
            color=color.rgba32(7, 10, 19, alpha),
            z=0.5,
        )
        return panel

    def _add_ui_quad(
        self,
        parent: Entity,
        *,
        position: tuple[float, float],
        scale: tuple[float, float],
        quad_color: object,
        z: float,
    ) -> Entity:
        return Entity(
            parent=parent,
            model="quad",
            position=position,
            scale=scale,
            color=quad_color,
            z=z,
        )

    def _build_main_menu(self) -> None:
        self._main_menu_panel = self._make_panel(248)
        Text(
            text="三维俄罗斯方块",
            parent=self._main_menu_panel,
            origin=(0, 0),
            position=(0, 0.34),
            scale=3.2,
            color=ACCENT_COLOR,
        )
        Text(
            text="真三维 · 方块堆叠",
            parent=self._main_menu_panel,
            origin=(0, 0),
            position=(0, 0.26),
            scale=1.5,
            color=MUTED_TEXT_COLOR,
        )
        self._make_button(
            self._main_menu_panel,
            "开始游戏",
            (0, 0.15),
            (0.28, 0.08),
            self._open_setup_screen,
            text_size=1.25,
        )
        self._make_button(
            self._main_menu_panel,
            "排行榜与统计",
            (-0.165, 0.055),
            (0.29, 0.065),
            self._open_leaderboard,
            text_size=0.95,
        )
        self._make_button(
            self._main_menu_panel,
            "设置",
            (0.165, 0.055),
            (0.29, 0.065),
            self._open_main_settings,
            text_size=0.95,
        )
        self._make_button(
            self._main_menu_panel,
            "导入存档",
            (-0.165, -0.04),
            (0.29, 0.065),
            self._import_save_from_dialog,
            text_size=0.95,
        )
        self._make_button(
            self._main_menu_panel,
            "导出存档",
            (0.165, -0.04),
            (0.29, 0.065),
            self._export_save_to_dialog,
            text_size=0.95,
        )
        self._save_status_text = Text(
            text="",
            parent=self._main_menu_panel,
            origin=(0, 0),
            position=(0, -0.115),
            scale=0.85,
            color=ACCENT_COLOR,
        )
        Text(
            text=(
                "回车或点击“开始游戏”开始 · L 排行榜 · "
                "I 导入存档 · O 导出存档"
            ),
            parent=self._main_menu_panel,
            origin=(0, 0),
            position=(0, -0.18),
            scale=0.82,
            color=MUTED_TEXT_COLOR,
        )
        self._main_menu_controls_text = Text(
            text=self._controls_help_text(),
            parent=self._main_menu_panel,
            origin=(0, 0),
            position=(0, -0.33),
            scale=0.82,
            color=MUTED_TEXT_COLOR,
        )

    def _build_setup_panel(self) -> None:
        panel = self._make_panel(248)
        self._setup_panel = panel
        Text(
            text="模式与难度",
            parent=panel,
            origin=(0, 0),
            position=(0, 0.39),
            scale=2.4,
            color=ACCENT_COLOR,
        )
        Text(
            text="难度",
            parent=panel,
            origin=(0, 0),
            position=(0, 0.28),
            scale=1.25,
            color=TEXT_COLOR,
        )
        for difficulty, _, x_position in DIFFICULTY_BUTTONS:
            self._difficulty_buttons[difficulty] = self._make_button(
                panel,
                DIFFICULTY_LABELS[difficulty],
                (x_position, 0.19),
                (0.16, 0.06),
                lambda selected=difficulty: (
                    self._select_pending_difficulty(selected)
                ),
                text_size=0.95,
            )

        Text(
            text="模式",
            parent=panel,
            origin=(0, 0),
            position=(0, 0.085),
            scale=1.25,
            color=TEXT_COLOR,
        )
        for mode, _, x_position in MODE_BUTTONS:
            self._mode_buttons[mode] = self._make_button(
                panel,
                MODE_LABELS[mode],
                (x_position, 0.005),
                (0.20, 0.06),
                lambda selected=mode: self._select_pending_mode(selected),
                text_size=0.95,
            )

        self._setup_time_panel = Entity(parent=panel)
        Text(
            text="限时长度（秒）",
            parent=self._setup_time_panel,
            origin=(0, 0),
            position=(0, -0.11),
            scale=1.1,
            color=TEXT_COLOR,
        )
        for seconds, _, x_position in PRESET_OPTIONS:
            self._preset_buttons[seconds] = self._make_button(
                self._setup_time_panel,
                f"{seconds} 秒",
                (x_position, -0.19),
                (0.15, 0.055),
                lambda selected=seconds: self._select_pending_preset(
                    selected
                ),
                text_size=0.85,
            )
        Text(
            text="自定义",
            parent=self._setup_time_panel,
            origin=(1, 0),
            position=(-0.06, -0.275),
            scale=0.95,
            color=TEXT_COLOR,
        )
        self._custom_time_input = InputField(
            default_value=str(self._pending_duration_seconds),
            character_limit=8,
            parent=self._setup_time_panel,
            scale=(0.16, 0.055),
            position=(0.08, -0.275),
            color=BUTTON_COLOR,
            text_color=BUTTON_TEXT_COLOR,
            on_click=lambda: self._focus_custom_time_input(),
        )
        self._custom_time_input.submit_on = ["enter"]
        self._custom_time_input.on_submit = self._confirm_custom_time_input
        self._custom_time_input.on_value_changed = (
            self._on_custom_duration_changed
        )
        Text(
            text=CUSTOM_TIME_HINT,
            parent=self._setup_time_panel,
            origin=(-0.5, 0),
            position=(0.19, -0.275),
            scale=0.85,
            color=MUTED_TEXT_COLOR,
        )
        self._make_button(
            self._setup_time_panel,
            "确定",
            (0.42, -0.275),
            (0.09, 0.05),
            self._confirm_custom_time_input,
            text_size=0.8,
        )
        self._setup_error_text = Text(
            text=CUSTOM_TIME_ERROR,
            parent=self._setup_time_panel,
            origin=(0, 0),
            position=(0, -0.335),
            scale=0.85,
            color=WARNING_COLOR,
            enabled=False,
        )
        self._setup_endless_note = Text(
            text="无尽模式没有时间限制，顶出即结束。",
            parent=panel,
            origin=(0, 0),
            position=(0, -0.21),
            scale=1.0,
            color=MUTED_TEXT_COLOR,
        )
        self._make_button(
            panel,
            "开始游戏",
            (-0.12, -0.405),
            (0.20, 0.065),
            self._start_from_setup,
            text_size=1.0,
        )
        self._make_button(
            panel,
            "返回主菜单",
            (0.12, -0.405),
            (0.20, 0.065),
            self._return_to_main_menu,
            text_size=1.0,
        )
        Text(
            text=(
                "快捷键：1 / 2 / 3 难度   0 无尽   9 限时   "
                "4-7 预设时长   8 自定义   回车开始   Esc 返回"
            ),
            parent=panel,
            origin=(0, 0),
            position=(0, -0.47),
            scale=0.68,
            color=MUTED_TEXT_COLOR,
        )

    def _build_pause_panel(self) -> None:
        panel = self._make_panel(205)
        self._pause_panel = panel
        Text(
            text="游戏暂停",
            parent=panel,
            origin=(0, 0),
            position=(0, 0.28),
            scale=2.4,
            color=PAUSE_COLOR,
        )
        Text(
            text="游戏与计时已冻结",
            parent=panel,
            origin=(0, 0),
            position=(0, 0.205),
            scale=1.0,
            color=MUTED_TEXT_COLOR,
        )
        for label, y_position, callback in (
            ("继续游戏", 0.09, self._resume_game),
            ("重新开始", -0.01, self._restart_current_game),
            ("设置", -0.11, self._open_pause_settings),
            ("返回主菜单", -0.21, self._return_to_main_menu),
        ):
            self._make_button(
                panel,
                label,
                (0, y_position),
                (0.25, 0.06),
                callback,
                text_size=1.0,
            )
        self._pause_hint_text = Text(
            text="按 P 或 Esc 继续游戏",
            parent=panel,
            origin=(0, 0),
            position=(0, -0.36),
            scale=0.85,
            color=MUTED_TEXT_COLOR,
        )

    def _build_settings_panel(self) -> None:
        panel = self._make_panel(242)
        self._settings_panel = panel
        card_width = 1.26
        card_height = 0.88
        self._add_ui_quad(
            panel,
            position=(0, 0),
            scale=(card_width + 0.02, card_height + 0.02),
            quad_color=SETTINGS_CARD_BORDER_COLOR,
            z=0.48,
        )
        self._add_ui_quad(
            panel,
            position=(0, 0),
            scale=(card_width, card_height),
            quad_color=SETTINGS_CARD_COLOR,
            z=0.47,
        )
        Text(
            text="设置",
            parent=panel,
            origin=(0, 0),
            position=(0, 0.395),
            scale=1.8,
            color=ACCENT_COLOR,
        )
        self._add_ui_quad(
            panel,
            position=(0, 0.315),
            scale=(0.62, 0.062),
            quad_color=SETTINGS_TAB_STRIP_COLOR,
            z=0.45,
        )
        for page, label, x_position in (
            (_SettingsPage.GENERAL, "常规设置", -0.15),
            (_SettingsPage.CONTROLS, "键位设置", 0.15),
        ):
            self._settings_tab_buttons[page] = self._make_button(
                panel,
                label,
                (x_position, 0.315),
                (0.29, 0.052),
                lambda selected=page: self._select_settings_page(selected),
                text_size=0.85,
            )
        self._add_ui_quad(
            panel,
            position=(0, 0.275),
            scale=(1.10, 0.0025),
            quad_color=SETTINGS_DIVIDER_COLOR,
            z=0.45,
        )
        self._settings_general_page = Entity(parent=panel)
        self._settings_controls_page = Entity(parent=panel)
        self._build_settings_general_page()
        self._build_settings_controls_page()

        self._settings_status_text = Text(
            text="",
            parent=panel,
            origin=(0, 0),
            position=(0, -0.335),
            scale=0.82,
            color=MUTED_TEXT_COLOR,
        )
        self._settings_back_button = self._make_button(
            panel,
            "返回",
            (0, -0.395),
            (0.24, 0.052),
            self._back_from_settings,
            text_size=0.95,
        )

    def _build_settings_general_page(self) -> None:
        content_left = -0.55
        content_right = 0.55

        def add_group_header(text: str, y: float) -> None:
            self._add_ui_quad(
                self._settings_general_page,
                position=(content_left + 0.004, y),
                scale=(0.008, 0.026),
                quad_color=ACCENT_COLOR,
                z=0.44,
            )
            Text(
                text=text,
                parent=self._settings_general_page,
                origin=(-0.5, 0.5),
                position=(content_left + 0.022, y + 0.010),
                scale=0.82,
                color=ACCENT_COLOR,
            )

        def add_row_label(text: str, y: float) -> None:
            Text(
                text=text,
                parent=self._settings_general_page,
                origin=(-0.5, 0.5),
                position=(content_left + 0.03, y + 0.012),
                scale=0.86,
                color=TEXT_COLOR,
            )

        def add_toggle(key: str, label: str, y: float) -> None:
            add_row_label(label, y)
            self._setting_toggle_buttons[key] = self._make_button(
                self._settings_general_page,
                "",
                (content_right - 0.08, y),
                (0.16, 0.042),
                lambda setting=key: self._toggle_setting(setting),
                text_size=0.82,
            )

        def add_stepper(
            y: float,
            value_key: str,
            decrease: Callable[[], None],
            increase: Callable[[], None],
        ) -> None:
            self._make_button(
                self._settings_general_page,
                "-",
                (0.27, y),
                (0.06, 0.042),
                decrease,
                text_size=0.9,
            )
            self._setting_value_texts[value_key] = Text(
                text="",
                parent=self._settings_general_page,
                origin=(0, 0),
                position=(0.39, y),
                scale=0.9,
                color=ACCENT_COLOR,
            )
            self._make_button(
                self._settings_general_page,
                "+",
                (0.51, y),
                (0.06, 0.042),
                increase,
                text_size=0.9,
            )

        y_cursor = 0.240

        def next_group_header(text: str) -> None:
            nonlocal y_cursor
            add_group_header(text, y_cursor)
            y_cursor -= 0.034

        def next_row() -> float:
            nonlocal y_cursor
            row_y = y_cursor
            y_cursor -= 0.046
            return row_y

        def next_gap() -> None:
            nonlocal y_cursor
            y_cursor -= 0.014

        next_group_header("显示")
        add_toggle("ghost_piece", "幽灵方块", next_row())
        add_toggle("next_preview", "下一个方块预览", next_row())
        add_toggle("show_timer", "显示计时器", next_row())
        next_gap()

        next_group_header("视角")
        sensitivity_y = next_row()
        add_row_label("鼠标灵敏度（0.2–3.0）", sensitivity_y)
        add_stepper(
            sensitivity_y,
            "mouse_sensitivity",
            lambda: self._adjust_sensitivity(-SENSITIVITY_STEP),
            lambda: self._adjust_sensitivity(SENSITIVITY_STEP),
        )
        horizontal_y = next_row()
        add_row_label("水平视角方向", horizontal_y)
        self._horizontal_view_direction_button = self._make_button(
            self._settings_general_page,
            "",
            (content_right - 0.13, horizontal_y),
            (0.26, 0.042),
            self._toggle_horizontal_view_direction,
            text_size=0.8,
        )
        next_gap()

        next_group_header("音频")
        add_toggle("sound_enabled", "音效", next_row())
        volume_y = next_row()
        add_row_label("主音量（0–100%）", volume_y)
        add_stepper(
            volume_y,
            "master_volume",
            lambda: self._adjust_volume(-VOLUME_STEP),
            lambda: self._adjust_volume(VOLUME_STEP),
        )
        next_gap()

        next_group_header("全屏")
        add_toggle("fullscreen", "全屏显示", next_row())

    def _build_settings_controls_page(self) -> None:
        for index, action in enumerate(DEFAULT_KEY_BINDINGS):
            column = index // 10
            row = index % 10
            y_position = 0.235 - row * 0.050
            label_left = -0.52 if column == 0 else 0.06
            button_x = -0.13 if column == 0 else 0.45
            Text(
                text=_action_label(action),
                parent=self._settings_controls_page,
                origin=(-0.5, 0.5),
                position=(label_left, y_position + 0.012),
                scale=0.80,
                color=TEXT_COLOR,
            )
            self._binding_buttons[action] = self._make_button(
                self._settings_controls_page,
                "",
                (button_x, y_position),
                (0.20, 0.038),
                lambda selected=action: self._begin_rebinding(selected),
                text_size=0.70,
            )
        self._add_ui_quad(
            self._settings_controls_page,
            position=(0, 0.010),
            scale=(0.0025, 0.47),
            quad_color=SETTINGS_COLUMN_DIVIDER_COLOR,
            z=0.45,
        )

    def _controls_help_text(self) -> str:
        bindings = self._key_bindings

        def key(action: str) -> str:
            return _display_key(bindings[action])

        pause_display = key("pause")
        pause_help = (
            "Esc" if pause_display == "Esc" else f"{pause_display}/Esc"
        )

        return (
            f"移动：{key('move_forward')}/{key('move_backward')} "
            f"前后（随视角）、{key('move_left')}/{key('move_right')} 左右    "
            f"旋转：{key('rotate_z_negative')}/{key('rotate_z_positive')}、"
            f"{key('rotate_x_negative')}/{key('rotate_x_positive')}、"
            f"{key('rotate_y_negative')}/{key('rotate_y_positive')}\n"
            f"{key('soft_drop')} 软降    {key('hard_drop')} 硬降    "
            f"{key('hold')} 暂存    {pause_help} 暂停\n"
            f"视角：{key('orbit_left')}/{key('orbit_right')} 环绕，"
            f"{key('pitch_up')}/{key('pitch_down')} 俯仰    "
            f"{key('zoom_in')}/{key('zoom_out')} 缩放"
        )

    def _select_settings_page(self, page: _SettingsPage) -> None:
        self._rebinding_action = None
        self._settings_page = page
        self._set_settings_message(
            "点击键位按钮，然后按下新按键；Esc 取消（“暂停”除外）。"
            if page is _SettingsPage.CONTROLS
            else "更改会立即生效并保存。",
            MUTED_TEXT_COLOR,
        )
        self._refresh_settings_controls()

    def _set_settings_message(self, text: str, text_color: object) -> None:
        self._settings_status_text.text = text
        self._settings_status_text.color = text_color

    def _toggle_setting(self, key: str) -> None:
        current = bool(self._save_store.settings.get(key, False))
        self._update_setting(key, not current)

    def _adjust_sensitivity(self, delta: float) -> None:
        current = self._stored_sensitivity()
        adjusted = round(current + delta, 2)
        adjusted = max(MIN_SENSITIVITY, min(MAX_SENSITIVITY, adjusted))
        if adjusted == current:
            self._set_settings_message(
                "已达到灵敏度范围边界。", MUTED_TEXT_COLOR
            )
            return
        self._update_setting("mouse_sensitivity", adjusted)

    def _adjust_volume(self, delta: float) -> None:
        current = float(self._save_store.settings["master_volume"])
        adjusted = round(current + delta, 2)
        adjusted = max(
            MIN_MASTER_VOLUME, min(MAX_MASTER_VOLUME, adjusted)
        )
        if adjusted == current:
            self._set_settings_message(
                "已达到主音量范围边界。", MUTED_TEXT_COLOR
            )
            return
        self._update_setting("master_volume", adjusted)

    def _toggle_horizontal_view_direction(self) -> None:
        current = self._stored_horizontal_view_direction()
        next_direction = (
            HorizontalViewDirection.DRAG_SCENE
            if current is HorizontalViewDirection.FOLLOW_MOUSE
            else HorizontalViewDirection.FOLLOW_MOUSE
        )
        self._update_setting(
            "horizontal_view_direction", next_direction.value
        )

    def _update_setting(self, key: str, value: object) -> None:
        try:
            self._save_store.update_settings({key: value})
        except (SaveError, OSError) as exc:
            self._set_settings_message(f"保存设置失败：{exc}", WARNING_COLOR)
            self._refresh_settings_controls()
            return
        self._apply_runtime_settings()
        self._set_settings_message("设置已保存。", ACCENT_COLOR)

    def _apply_runtime_settings(self) -> None:
        settings = self._save_store.settings
        self._key_bindings = self._save_store.key_bindings
        self._actions_by_key = {
            key: action for action, key in self._key_bindings.items()
        }
        self._camera_rig.sensitivity = self._stored_sensitivity()
        self._camera_rig.horizontal_view_direction = (
            self._stored_horizontal_view_direction()
        )

        desired_fullscreen = bool(settings.get("fullscreen", False))
        if desired_fullscreen != self._fullscreen_applied:
            try:
                window.fullscreen = desired_fullscreen
            except Exception as exc:
                print(f"Tetris3D: 无法切换全屏：{exc}")
            else:
                self._fullscreen_applied = desired_fullscreen

        controls_help = self._controls_help_text()
        self._hud_controls_text.text = controls_help
        self._main_menu_controls_text.text = controls_help
        pause_key = self._key_bindings["pause"]
        self._pause_hint_text.text = (
            "按 Esc 继续游戏"
            if pause_key == "escape"
            else (
                f"按 {_display_key(pause_key)} 或 Esc 继续游戏"
            )
        )
        self._apply_camera()
        self._refresh_view()
        self._refresh_settings_controls()

    def _refresh_settings_controls(self) -> None:
        settings = self._save_store.settings
        for key, button in self._setting_toggle_buttons.items():
            enabled = bool(settings.get(key, False))
            button.text = "开" if enabled else "关"
            button.color = BUTTON_ACTIVE_COLOR if enabled else BUTTON_COLOR

        sensitivity = self._stored_sensitivity()
        self._setting_value_texts["mouse_sensitivity"].text = f"{sensitivity:g}"
        volume = float(settings["master_volume"])
        self._setting_value_texts["master_volume"].text = (
            f"{round(volume * 100)}%"
        )
        self._horizontal_view_direction_button.text = (
            HORIZONTAL_VIEW_DIRECTION_LABELS[
                self._stored_horizontal_view_direction()
            ]
        )

        for page, button in self._settings_tab_buttons.items():
            button.color = (
                BUTTON_ACTIVE_COLOR
                if page is self._settings_page
                else BUTTON_COLOR
            )
        self._settings_general_page.enabled = (
            self._settings_page is _SettingsPage.GENERAL
        )
        self._settings_controls_page.enabled = (
            self._settings_page is _SettingsPage.CONTROLS
        )

        for action, button in self._binding_buttons.items():
            if action == self._rebinding_action:
                button.text = "按下按键…"
                button.color = BUTTON_ACTIVE_COLOR
            else:
                button.text = _display_key(self._key_bindings[action])
                button.color = BUTTON_COLOR
        self._settings_back_button.text = (
            "返回主菜单"
            if self._settings_return_view is _View.MAIN_MENU
            else "返回暂停菜单"
        )

    def _begin_rebinding(self, action: str) -> None:
        if action not in DEFAULT_KEY_BINDINGS:
            return
        if self._rebinding_action == action:
            self._cancel_rebinding("已取消重绑定。")
            return
        self._rebinding_action = action
        self._hard_drop_held = False
        cancel_hint = (
            "点击当前按钮取消"
            if action == "pause"
            else "Esc 取消"
        )
        self._set_settings_message(
            f"请按下「{_action_label(action)}」的新按键（{cancel_hint}）。",
            ACCENT_COLOR,
        )
        self._refresh_settings_controls()

    def _cancel_rebinding(self, message: str | None = None) -> None:
        if self._rebinding_action is None:
            return
        self._rebinding_action = None
        self._refresh_settings_controls()
        if message is not None:
            self._set_settings_message(message, MUTED_TEXT_COLOR)

    def _handle_settings_key(self, key: str) -> bool:
        if self._rebinding_action is not None:
            return self._capture_rebinding_key(key)
        if key == "escape":
            self._back_from_settings()
            return True
        return False

    def _capture_rebinding_key(self, key: str) -> bool:
        action = self._rebinding_action
        if action is None:
            return False
        if "mouse" in key or key in WHEEL_ZOOM_DIRECTIONS:
            return False
        if key.endswith(" hold") or _is_key_release(key):
            return True
        normalized = key.strip().lower()
        if not normalized:
            return True
        if normalized == "escape" and action != "pause":
            self._cancel_rebinding("已取消重绑定。")
            return True
        try:
            self._save_store.update_key_bindings({action: normalized})
        except KeyBindingConflictError as exc:
            other_action = (
                exc.second_action
                if exc.first_action == action
                else exc.first_action
            )
            self._set_settings_message(
                f"按键冲突：「{_display_key(normalized)}」已被"
                f"「{_action_label(other_action)}」使用，"
                f"未修改「{_action_label(action)}」。",
                WARNING_COLOR,
            )
            return True
        except (SaveError, OSError) as exc:
            self._rebinding_action = None
            self._set_settings_message(f"保存键位失败：{exc}", WARNING_COLOR)
            self._refresh_settings_controls()
            return True

        self._rebinding_action = None
        self._hard_drop_held = False
        self._apply_runtime_settings()
        self._set_settings_message(
            f"已绑定「{_action_label(action)}」为 "
            f"{_display_key(normalized)}。",
            ACCENT_COLOR,
        )
        return True

    def _build_result_panel(self) -> None:
        panel = self._make_panel(242)
        self._result_panel = panel
        Text(
            text="本局结束",
            parent=panel,
            origin=(0, 0),
            position=(0, 0.32),
            scale=2.5,
            color=ACCENT_COLOR,
        )
        self._result_reason_text = Text(
            text="",
            parent=panel,
            origin=(0, 0),
            position=(0, 0.225),
            scale=1.25,
            color=WARNING_COLOR,
        )
        self._result_stats_text = Text(
            text="",
            parent=panel,
            origin=(-0.5, 0.5),
            position=(-0.18, 0.13),
            line_height=1.35,
            scale=1.15,
            color=TEXT_COLOR,
        )
        self._result_record_text = Text(
            text="",
            parent=panel,
            origin=(0, 0),
            position=(0, -0.155),
            scale=0.9,
            color=ACCENT_COLOR,
        )
        self._make_button(
            panel,
            "重新开始",
            (-0.12, -0.27),
            (0.21, 0.065),
            self._restart_current_game,
            text_size=1.0,
        )
        self._make_button(
            panel,
            "返回主菜单",
            (0.12, -0.27),
            (0.21, 0.065),
            self._return_to_main_menu,
            text_size=1.0,
        )
        Text(
            text="按回车键重新开始，按 Esc 返回主菜单",
            parent=panel,
            origin=(0, 0),
            position=(0, -0.38),
            scale=0.78,
            color=MUTED_TEXT_COLOR,
        )

    def _build_leaderboard_panel(self) -> None:
        panel = self._make_panel(252)
        self._leaderboard_panel = panel
        Text(
            text="排行榜与统计",
            parent=panel,
            origin=(0, 0),
            position=(0, 0.455),
            scale=2.0,
            color=ACCENT_COLOR,
        )
        self._leaderboard_global_text = Text(
            text="",
            parent=panel,
            origin=(0, 0),
            position=(0, 0.395),
            scale=0.9,
            color=TEXT_COLOR,
        )
        self._leaderboard_best_texts: dict[str, Text] = {}
        self._leaderboard_entries_texts: dict[str, Text] = {}
        column_lefts = (-0.855, 0.015)
        row_tops = (0.335, 0.125, -0.085)
        difficulties = (
            Difficulty.EASY,
            Difficulty.NORMAL,
            Difficulty.HARD,
        )
        modes = (GameMode.ENDLESS, GameMode.TIMED)
        for row, difficulty in enumerate(difficulties):
            for column, mode in enumerate(modes):
                key = combination_id(mode, difficulty)
                left = column_lefts[column]
                top = row_tops[row]
                Entity(
                    parent=panel,
                    model="quad",
                    position=(left + 0.41, top - 0.095),
                    scale=(0.82, 0.195),
                    color=color.rgba32(18, 32, 52, 230),
                    z=0.45,
                )
                self._leaderboard_best_texts[key] = Text(
                    text="",
                    parent=panel,
                    origin=(-0.5, 0.5),
                    position=(left + 0.03, top - 0.012),
                    scale=0.82,
                    color=ACCENT_COLOR,
                )
                self._leaderboard_entries_texts[key] = Text(
                    text="",
                    parent=panel,
                    origin=(-0.5, 0.5),
                    position=(left + 0.06, top - 0.055),
                    line_height=1.12,
                    scale=0.7,
                    color=TEXT_COLOR,
                )
        self._make_button(
            panel,
            "返回主菜单",
            (0, -0.425),
            (0.24, 0.06),
            self._return_to_main_menu,
            text_size=0.95,
        )
        Text(
            text="按 Esc 返回主菜单",
            parent=panel,
            origin=(0, 0),
            position=(0.32, -0.425),
            scale=0.78,
            color=MUTED_TEXT_COLOR,
        )

    def _refresh_leaderboard(self) -> None:
        stats = self._save_store.stats
        self._leaderboard_global_text.text = (
            f"总场次 {stats.total_games}    "
            f"总消层数 {stats.total_cleared_layers}    "
            f"最长存活 {_format_elapsed(stats.longest_survival_ms)}    "
            f"最高连击 x{stats.max_combo}"
        )
        for mode, difficulty in ALL_COMBINATIONS:
            key = combination_id(mode, difficulty)
            best = self._save_store.best_for(mode, difficulty)
            self._leaderboard_best_texts[key].text = (
                f"{MODE_LABELS[mode]} · {DIFFICULTY_LABELS[difficulty]}    "
                f"最高分 {best.high_score}    最高连击 x{best.max_combo}"
            )
            entries = self._save_store.leaderboard(mode, difficulty)
            entries_text = self._leaderboard_entries_texts[key]
            if entries:
                entries_text.text = "\n".join(
                    _format_leaderboard_entry(rank, entry)
                    for rank, entry in enumerate(entries, start=1)
                )
                entries_text.color = TEXT_COLOR
            else:
                entries_text.text = "暂无记录 —— 完成一局后成绩会出现在这里。"
                entries_text.color = MUTED_TEXT_COLOR

    def _build_hud(self) -> None:
        self._hud_root = Entity(parent=camera.ui)
        self._stats_text = Text(
            text="",
            parent=self._hud_root,
            origin=(-0.5, 0.5),
            position=(-0.86, 0.45),
            line_height=1.25,
            scale=1.5,
            color=TEXT_COLOR,
        )
        self._hud_controls_text = Text(
            text=self._controls_help_text(),
            parent=self._hud_root,
            origin=(-0.5, 0.5),
            position=(-0.86, -0.36),
            line_height=1.2,
            scale=0.82,
            color=MUTED_TEXT_COLOR,
        )
        self._preview_root = Entity(
            parent=camera,
            position=(0, 0, PREVIEW_DEPTH),
            rotation=(0, 35, 0),
        )
        self._position_preview()
        self._preview_label = Text(
            text="下一个方块",
            parent=self._hud_root,
            origin=(0, 0),
            position=(0.60, 0.40),
            scale=1.5,
            color=MUTED_TEXT_COLOR,
        )

    def _set_view(self, view: _View) -> None:
        self._view = view
        self._main_menu_panel.enabled = view is _View.MAIN_MENU
        self._setup_panel.enabled = view is _View.SETUP
        self._pause_panel.enabled = view is _View.PAUSED
        self._settings_panel.enabled = view in (
            _View.SETTINGS,
            _View.PAUSE_SETTINGS,
        )
        self._result_panel.enabled = view is _View.RESULT
        self._leaderboard_panel.enabled = view is _View.LEADERBOARD
        show_hud = view in _IN_GAME_VIEWS
        self._hud_root.enabled = show_hud
        preview_enabled = show_hud and bool(
            self._save_store.settings.get("next_preview", True)
        )
        self._preview_root.enabled = preview_enabled
        self._preview_label.enabled = (
            preview_enabled and self._preview_kind is not None
        )
        if view is not _View.SETUP:
            self._custom_time_input.active = False
        if view not in (_View.SETTINGS, _View.PAUSE_SETTINGS):
            self._rebinding_action = None

    def _open_setup_screen(self) -> None:
        self._setup_error_text.enabled = False
        self._custom_time_input.active = False
        self._set_view(_View.SETUP)
        self._refresh_setup_controls()

    def _open_leaderboard(self) -> None:
        self._refresh_leaderboard()
        self._set_view(_View.LEADERBOARD)

    def _set_save_status(self, text: str, status_color: object) -> None:
        self._save_status_text.text = text
        self._save_status_text.color = status_color

    def _save_dialog_directory(self) -> Path:
        directory = self._save_store.path.parent
        return directory if directory.is_dir() else Path.home()

    def _apply_save_file_operation(
        self,
        path: Path,
        *,
        operation: Callable[[Path], None],
        action: str,
    ) -> bool:
        try:
            operation(path)
        except (SaveError, OSError) as exc:
            title = f"{action}失败"
            self._set_save_status(f"{title}：{path.name}", WARNING_COLOR)
            print(f"Tetris3D: {title}：{exc}")
            _show_error(title, str(exc))
            return False
        self._set_save_status(
            f"已{action}存档：{path.name}", ACCENT_COLOR
        )
        return True

    def _import_save_from_dialog(self) -> None:
        source = _choose_import_file(self._save_dialog_directory())
        if source is None:
            return
        if not _confirm_import_overwrite(source):
            self._set_save_status("已取消导入存档。", MUTED_TEXT_COLOR)
            return
        if not self._apply_save_file_operation(
            source,
            operation=self._save_store.import_from,
            action="导入",
        ):
            return
        self._refresh_leaderboard()
        self._apply_runtime_settings()

    def _export_save_to_dialog(self) -> None:
        target = _choose_export_file(
            self._save_dialog_directory(), "tetris3d-save.json"
        )
        if target is None:
            return
        self._apply_save_file_operation(
            target,
            operation=self._save_store.export_to,
            action="导出",
        )

    def _select_pending_difficulty(self, difficulty: Difficulty) -> None:
        self._pending_difficulty = difficulty
        self._refresh_setup_controls()

    def _select_pending_mode(self, mode: GameMode) -> None:
        self._pending_mode = mode
        self._setup_error_text.enabled = False
        if mode is GameMode.TIMED:
            self._pending_duration_seconds = self._duration_from_input()
        self._refresh_setup_controls()

    def _select_pending_preset(self, seconds: int) -> None:
        self._pending_mode = GameMode.TIMED
        self._pending_duration_seconds = seconds
        self._custom_time_input.text = str(seconds)
        self._setup_error_text.enabled = False
        self._custom_time_input.active = False
        self._refresh_setup_controls()

    def _focus_custom_time_input(self) -> None:
        self._pending_mode = GameMode.TIMED
        self._setup_error_text.enabled = False
        self._custom_time_input.active = True
        self._refresh_setup_controls()

    def _cancel_custom_time_input(self) -> None:
        self._custom_time_input.active = False
        self._setup_error_text.enabled = False

    def _on_custom_duration_changed(self) -> None:
        if self._pending_mode is not GameMode.TIMED:
            return
        self._pending_duration_seconds = self._duration_from_input()
        if self._pending_duration_seconds is not None:
            self._setup_error_text.enabled = False
        self._refresh_setup_controls()

    def _duration_from_input(self) -> int | None:
        try:
            return parse_time_limit_seconds(self._custom_time_input.text)
        except ValueError:
            return None

    def _confirm_custom_time_input(self) -> None:
        self._pending_mode = GameMode.TIMED
        seconds = self._duration_from_input()
        self._pending_duration_seconds = seconds
        self._setup_error_text.enabled = seconds is None
        self._custom_time_input.active = False
        self._refresh_setup_controls()

    def _refresh_setup_controls(self) -> None:
        for difficulty, button in self._difficulty_buttons.items():
            button.color = (
                BUTTON_ACTIVE_COLOR
                if difficulty is self._pending_difficulty
                else BUTTON_COLOR
            )
        for mode, button in self._mode_buttons.items():
            button.color = (
                BUTTON_ACTIVE_COLOR
                if mode is self._pending_mode
                else BUTTON_COLOR
            )
        timed = self._pending_mode is GameMode.TIMED
        if self._setup_panel.enabled:
            self._setup_time_panel.enabled = timed
            self._setup_endless_note.enabled = not timed
            if timed:
                for seconds, button in self._preset_buttons.items():
                    button.color = (
                        BUTTON_ACTIVE_COLOR
                        if seconds == self._pending_duration_seconds
                        else BUTTON_COLOR
                    )

    def _start_from_setup(self) -> None:
        duration_seconds: int | None = None
        if self._pending_mode is GameMode.TIMED:
            duration_seconds = self._duration_from_input()
            if duration_seconds is None:
                self._pending_duration_seconds = None
                self._setup_error_text.enabled = True
                self._refresh_setup_controls()
                return
            self._pending_duration_seconds = duration_seconds
        self._start_game(
            difficulty=self._pending_difficulty,
            mode=self._pending_mode,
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
        self._pending_difficulty = difficulty
        self._pending_mode = mode
        if duration_seconds is not None:
            self._pending_duration_seconds = duration_seconds
            self._custom_time_input.text = str(duration_seconds)
        self._elapsed_ms = 0.0
        self._hard_drop_held = False
        self._result_recorded = False
        self._result_record_text.text = ""
        self._clear_effects()
        self._setup_error_text.enabled = False
        self._custom_time_input.active = False
        self._set_view(_View.PLAYING)
        self._refresh_view()

    def _restart_current_game(self) -> None:
        snapshot = self.session.snapshot()
        self._start_game(
            difficulty=snapshot.difficulty,
            mode=snapshot.mode,
            duration_seconds=snapshot.duration_seconds,
        )

    def _resume_game(self) -> None:
        if self.session.resume():
            self._set_view(_View.PLAYING)

    def _open_main_settings(self) -> None:
        self._open_settings(_View.MAIN_MENU)

    def _open_pause_settings(self) -> None:
        self._open_settings(_View.PAUSED)

    def _open_settings(self, return_view: _View) -> None:
        self._settings_return_view = return_view
        self._settings_page = _SettingsPage.GENERAL
        self._rebinding_action = None
        view = (
            _View.PAUSE_SETTINGS
            if return_view is _View.PAUSED
            else _View.SETTINGS
        )
        self._set_view(view)
        self._refresh_settings_controls()
        self._set_settings_message("更改会立即生效并保存。", MUTED_TEXT_COLOR)

    def _back_from_settings(self) -> None:
        self._rebinding_action = None
        self._set_settings_message("", MUTED_TEXT_COLOR)
        self._set_view(self._settings_return_view)

    def _return_to_main_menu(self) -> None:
        snapshot = self.session.snapshot()
        if not snapshot.game_over and not snapshot.paused:
            self.session.pause()
        self._custom_time_input.active = False
        self._set_view(_View.MAIN_MENU)
        self._refresh_view()

    def _populate_result(self, snapshot: GameSnapshot) -> None:
        end_reason = END_REASON_LABELS.get(
            snapshot.end_reason, "本局结束"
        )
        self._result_reason_text.text = f"结束原因：{end_reason}"
        self._result_stats_text.text = (
            f"分数          {snapshot.score}\n"
            f"消层数        {snapshot.total_cleared_layers}\n"
            f"存活时间      {_format_elapsed(snapshot.elapsed_time_ms)}\n"
            f"等级          {snapshot.level}\n"
            f"模式与难度    {MODE_LABELS[snapshot.mode]} / "
            f"{DIFFICULTY_LABELS[snapshot.difficulty]}"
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

        grid = color.rgba32(105, 185, 255, 70)

        # Translucent panes give the frame a glass feel without hiding
        # interior cubes. The pane of the face currently facing the player
        # is brightened dynamically in _refresh_forward_indicator.
        self._face_glass: dict[BoardFace, Entity] = {
            BoardFace.BACK: self._add_box(
                (0, height / 2, -depth / 2),
                (width, height, 0.01),
                FACE_GLASS_COLOR,
                name="back_glass",
            ),
            BoardFace.FRONT: self._add_box(
                (0, height / 2, depth / 2),
                (width, height, 0.01),
                FACE_GLASS_COLOR,
                name="front_glass",
            ),
            BoardFace.LEFT: self._add_box(
                (-width / 2, height / 2, 0),
                (0.01, height, depth),
                FACE_GLASS_COLOR,
                name="left_glass",
            ),
            BoardFace.RIGHT: self._add_box(
                (width / 2, height / 2, 0),
                (0.01, height, depth),
                FACE_GLASS_COLOR,
                name="right_glass",
            ),
        }
        self._add_box(
            (0, -0.01, 0),
            (width, 0.02, depth),
            color.rgba(0.38, 0.72, 1.0, 0.10),
            name="floor_glass",
        )

        # Glass frame: four corner posts plus top and bottom beams. Each
        # entity is tracked per face so the facing border can brighten.
        self._face_frame: dict[BoardFace, list[Entity]] = {
            face: [] for face in BoardFace
        }
        for x_face, x in (
            (BoardFace.LEFT, -width / 2),
            (BoardFace.RIGHT, width / 2),
        ):
            for z_face, z in (
                (BoardFace.BACK, -depth / 2),
                (BoardFace.FRONT, depth / 2),
            ):
                post = self._add_box(
                    (x, height / 2, z),
                    (0.12, height + 0.12, 0.12),
                    FRAME_COLOR,
                    name="frame_post",
                )
                self._face_frame[x_face].append(post)
                self._face_frame[z_face].append(post)
        for y in (0.0, height):
            for z_face, z in (
                (BoardFace.BACK, -depth / 2),
                (BoardFace.FRONT, depth / 2),
            ):
                beam = self._add_box(
                    (0, y, z),
                    (width + 0.12, 0.10, 0.10),
                    FRAME_COLOR,
                    name="frame_beam",
                )
                self._face_frame[z_face].append(beam)
            for x_face, x in (
                (BoardFace.LEFT, -width / 2),
                (BoardFace.RIGHT, width / 2),
            ):
                beam = self._add_box(
                    (x, y, 0),
                    (0.10, 0.10, depth + 0.12),
                    FRAME_COLOR,
                    name="frame_beam",
                )
                self._face_frame[x_face].append(beam)

        self._build_forward_arrows(width, depth)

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

    def _build_forward_arrows(self, width: float, depth: float) -> None:
        self._face_arrows: dict[BoardFace, Entity] = {}
        for face in BoardFace:
            forward_x, forward_z = face_forward_world(face)
            right_x, right_z = face_right_world(face)
            # The inward direction points away from the face's outward side.
            edge_x = -forward_x * (width / 2.0 + 0.03)
            edge_z = -forward_z * (depth / 2.0 + 0.03)
            root = Entity(parent=self, enabled=False, name="forward_arrow")
            parts = (
                # (distance along forward, lateral offset, length, width)
                (-0.66, 0.0, 0.56, 0.14),
                (-0.27, 0.0, 0.16, 0.70),
                (-0.12, 0.0, 0.16, 0.46),
                (0.03, 0.0, 0.16, 0.20),
            )
            for distance, lateral, length, breadth in parts:
                center_x = (
                    edge_x + forward_x * distance + right_x * lateral
                )
                center_z = (
                    edge_z + forward_z * distance + right_z * lateral
                )
                if abs(forward_x) > 0.5:
                    scale = (length, 0.06, breadth)
                else:
                    scale = (breadth, 0.06, length)
                Entity(
                    parent=root,
                    model="cube",
                    position=(center_x, 0.085, center_z),
                    scale=scale,
                    color=FORWARD_ARROW_COLOR,
                    shader=unlit_shader,
                )
            self._face_arrows[face] = root

    def _refresh_forward_indicator(self) -> None:
        face = facing_face(self._camera_rig.yaw)
        if face is self._facing_face:
            return
        self._facing_face = face
        for candidate, glass in self._face_glass.items():
            glass.color = (
                FACE_GLASS_HIGHLIGHT_COLOR
                if candidate is face
                else FACE_GLASS_COLOR
            )
        for entities in self._face_frame.values():
            for entity in entities:
                entity.color = FRAME_COLOR
        for entity in self._face_frame[face]:
            entity.color = FRAME_HIGHLIGHT_COLOR
        for candidate, arrow in self._face_arrows.items():
            arrow.enabled = candidate is face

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

    def _show_result(self, snapshot: GameSnapshot) -> None:
        self._populate_result(snapshot)
        self._result_record_text.text = ""
        if not self._result_recorded:
            self._result_recorded = True
            self._record_finished_game(snapshot)
        self._set_view(_View.RESULT)

    def _record_finished_game(self, snapshot: GameSnapshot) -> None:
        try:
            rank = self._save_store.record_game(
                GameRecord.from_snapshot(snapshot)
            )
        except (SaveError, OSError) as exc:
            print(f"Tetris3D: 保存本局成绩失败：{exc}")
            self._result_record_text.text = (
                "成绩保存失败：请检查存档位置是否可写。"
            )
            self._result_record_text.color = WARNING_COLOR
            return
        if rank is None:
            self._result_record_text.text = (
                "本局未进入该组合的排行榜前五名。"
            )
            self._result_record_text.color = MUTED_TEXT_COLOR
            return
        self._result_record_text.text = (
            f"已记入排行榜：{MODE_LABELS[snapshot.mode]} / "
            f"{DIFFICULTY_LABELS[snapshot.difficulty]} 第 {rank} 名"
        )
        self._result_record_text.color = ACCENT_COLOR

    def _prepare_sounds(self) -> None:
        try:
            self._sound_files = write_sound_files(
                self._save_store.path.parent / SOUND_DIRECTORY_NAME
            )
        except OSError as exc:
            print(f"Tetris3D: 无法生成音效文件：{exc}")
            self._sound_files = {}

    def _play_sound(self, event: GameEvent) -> None:
        settings = self._save_store.settings
        if not bool(settings["sound_enabled"]):
            return
        clip_path = self._sound_files.get(event.kind)
        if clip_path is None or self._audio_unavailable:
            return
        master_volume = float(settings["master_volume"])
        volume = max(
            MIN_MASTER_VOLUME, min(MAX_MASTER_VOLUME, master_volume)
        )
        if volume <= 0.0:
            return
        pitch = 1.0
        if event.kind is GameEventKind.COMBO:
            pitch = 1.0 + 0.08 * min(max(event.combo - 2, 0), 6)
        try:
            Audio(
                clip_path,
                volume=volume,
                pitch=pitch,
                autoplay=True,
                auto_destroy=True,
            )
        except Exception as exc:
            # Missing audio devices surface as backend-specific exceptions.
            self._audio_unavailable = True
            print(f"Tetris3D: 无法播放音效：{exc}")

    def _handle_game_event(self, event: GameEvent) -> None:
        self._play_sound(event)
        if event.kind is GameEventKind.LAYER_CLEAR and event.cleared_layers:
            self._spawn_layer_effects(event.cleared_layers)

    def _spawn_layer_effects(self, layers: tuple[int, ...]) -> None:
        for layer in layers:
            flash = Entity(
                parent=self,
                model="cube",
                name="layer_flash",
                position=(0.0, layer + 0.5, 0.0),
                scale=(BOARD_WIDTH + 0.04, 0.86, BOARD_DEPTH + 0.04),
                color=color.rgba32(
                    *LAYER_FLASH_RGB, LAYER_FLASH_PEAK_ALPHA
                ),
                shader=unlit_shader,
            )
            self._flash_effects.append(
                _FlashEffect(
                    entity=flash,
                    elapsed=0.0,
                    duration=LAYER_FLASH_DURATION,
                    rgb=LAYER_FLASH_RGB,
                    peak_alpha=LAYER_FLASH_PEAK_ALPHA,
                )
            )
            for _ in range(PARTICLES_PER_LAYER):
                cell_x = random.randrange(BOARD_WIDTH)
                cell_y = random.randrange(BOARD_DEPTH)
                x, y, z = cell_to_world((cell_x, cell_y, layer))
                x += random.uniform(-0.3, 0.3)
                z += random.uniform(-0.3, 0.3)
                rgb = random.choice(PARTICLE_RGBS)
                base_scale = random.uniform(0.10, 0.22)
                particle = Entity(
                    parent=self,
                    model="cube",
                    name="clear_particle",
                    position=(x, y + random.uniform(-0.15, 0.15), z),
                    scale=(base_scale, base_scale, base_scale),
                    color=color.rgba32(*rgb, 235),
                    shader=unlit_shader,
                )
                angle = random.uniform(0.0, 2.0 * math.pi)
                speed = random.uniform(1.0, 3.6)
                self._particle_effects.append(
                    _ParticleEffect(
                        entity=particle,
                        velocity=(
                            math.cos(angle) * speed,
                            random.uniform(1.2, 4.4),
                            math.sin(angle) * speed,
                        ),
                        age=0.0,
                        lifetime=random.uniform(0.38, 0.8),
                        base_scale=base_scale,
                        rgb=rgb,
                    )
                )

    def _update_effects(self, dt_seconds: float) -> None:
        if not self._flash_effects and not self._particle_effects:
            return
        delta = max(0.0, min(dt_seconds, PARTICLE_MAX_DT))
        for flash in list(self._flash_effects):
            flash.elapsed += delta
            progress = flash.elapsed / flash.duration
            if progress >= 1.0:
                destroy(flash.entity)
                self._flash_effects.remove(flash)
                continue
            red, green, blue = flash.rgb
            alpha = max(0, int(flash.peak_alpha * (1.0 - progress)))
            flash.entity.color = color.rgba32(red, green, blue, alpha)
        for particle in list(self._particle_effects):
            particle.age += delta
            if particle.age >= particle.lifetime:
                destroy(particle.entity)
                self._particle_effects.remove(particle)
                continue
            vx, vy, vz = particle.velocity
            x, y, z = particle.entity.position
            particle.velocity = (vx, vy - PARTICLE_GRAVITY * delta, vz)
            particle.entity.position = (
                x + vx * delta,
                y + vy * delta,
                z + vz * delta,
            )
            progress = particle.age / particle.lifetime
            scale = particle.base_scale * max(0.15, 1.0 - progress * 0.85)
            particle.entity.scale = (scale, scale, scale)
            red, green, blue = particle.rgb
            alpha = int(235 * (1.0 - progress) ** 0.7)
            particle.entity.color = color.rgba32(red, green, blue, alpha)

    def _clear_effects(self) -> None:
        for flash in self._flash_effects:
            destroy(flash.entity)
        self._flash_effects.clear()
        for particle in self._particle_effects:
            destroy(particle.entity)
        self._particle_effects.clear()

    def _refresh_view(self) -> None:
        snapshot = self.session.snapshot()
        for event in self.session.drain_events():
            self._handle_game_event(event)
        if self._view is _View.PLAYING and snapshot.game_over:
            self._show_result(snapshot)
        settings = self._save_store.settings
        if snapshot.mode is GameMode.TIMED:
            clock_line = (
                f"剩余时间    "
                f"{_format_countdown(snapshot.remaining_time_ms or 0)}"
            )
        else:
            clock_line = f"已用时间    {_format_elapsed(snapshot.elapsed_time_ms)}"
        stats_lines = [
            f"分数          {snapshot.score}",
            f"等级          {snapshot.level}",
            f"累计消层      {snapshot.total_cleared_layers}",
            f"连击          x{snapshot.combo}   本次加分 +{snapshot.combo_bonus}",
        ]
        if bool(settings.get("show_timer", True)):
            stats_lines.append(clock_line)
        stats_lines.extend(
            [
                f"模式          {MODE_LABELS[snapshot.mode]}",
                f"难度          {DIFFICULTY_LABELS[snapshot.difficulty]}",
                f"暂存          {self._held_state_text(snapshot)}",
            ]
        )
        self._stats_text.text = "\n".join(stats_lines)

        ghost_tetracube = snapshot.ghost_tetracube
        show_ghost = bool(
            settings.get("ghost_piece", True)
        )
        ghost = (
            {}
            if ghost_tetracube is None or not show_ghost
            else {
                cell: ghost_tetracube.kind
                for cell in ghost_tetracube.cells
            }
        )
        _sync_cubes(
            self._ghost_entities,
            ghost,
            parent=self,
            scale=GHOST_SCALE,
            colors=GHOST_COLORS,
        )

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
        show_preview = (
            bool(settings.get("next_preview", True))
            and self._view in _IN_GAME_VIEWS
        )
        self._preview_root.enabled = show_preview
        self._preview_kind = self._sync_preview(
            self._preview_root,
            self._preview_cubes,
            self._preview_kind,
            snapshot.next_kind if show_preview else None,
        )
        self._preview_label.enabled = (
            show_preview and snapshot.next_kind is not None
        )

    @staticmethod
    def _held_state_text(snapshot: GameSnapshot) -> str:
        if snapshot.held_kind is None:
            return "无"
        label = TETRACUBE_LABELS[snapshot.held_kind]
        if snapshot.hold_used:
            return f"{label}（本落块已使用）"
        return label


def _configure_view() -> None:
    window.color = color.rgb32(7, 10, 19)
    camera.fov = CAMERA_FOV
    _apply_camera_rig(_make_camera_rig())


def main() -> None:
    app = Ursina(
        title="Tetris3D - 三维俄罗斯方块",
        borderless=False,
        fullscreen=False,
        size=WINDOW_SIZE,
        vsync=True,
        development_mode=False,
        editor_ui_enabled=False,
    )
    _configure_view()
    GameController()
    app.run()
