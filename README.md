# Tetris3D

真 3D 俄罗斯方块：5 宽 × 5 深 × 12 高的棋盘，Python 3.13 + Ursina。
规则核心在 `tetris3d/rules/`，不依赖 Ursina。

## 环境

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

## 运行

```powershell
.\.venv\Scripts\python.exe -m tetris3d
```

启动后进入简体中文主菜单：点击“开始游戏”或按 Enter 进入“模式与难度”选择。可点击按钮或使用快捷键：`1`/`2`/`3` 选择简单/普通/困难，`0` 选择无尽模式，`9` 选择限时模式，`4`–`7` 选择 60/120/180/300 秒预设，`8` 聚焦自定义秒数输入框（10–3600 的整数，按 Enter 或“确定”生效），Enter 开始对局，Esc 返回主菜单。

游戏内控制：`W`/`S` 沿深度前后移动，`A`/`D` 沿宽度左右移动；`Q`/`E` 绕竖轴（Z）旋转，`R`/`F` 绕左右轴（X）旋转，`T`/`G` 绕前后轴（Y）旋转；按住左 Shift 软降，空格硬降，`C` 暂存；`P`/`Esc` 暂停并打开暂停菜单（继续游戏/重新开始/设置/返回主菜单）。

视角控制：按住鼠标右键拖动环绕视角（水平 360°、俯仰限制在 -80° 到 80°），不捕获鼠标；方向键 `←`/`→` 环绕、`↑`/`↓` 俯仰；滚轮或 `PageUp`/`PageDown` 缩放，缩放范围 0.6×–1.6×。鼠标灵敏度范围 0.2–3.0，默认 1.0，可通过 `GameController(mouse_sensitivity=...)` 或 `set_mouse_sensitivity()` 设置。

游戏内 HUD 显示分数、等级、累计消层数、连击数与本次加分、当前模式与难度、已用时间/剩余倒计时、暂存方块及其使用状态，以及下一个方块的 3D 预览。本局结束后的结算界面显示分数、消层数、存活时间与结束原因（顶出或时间到），可重新开始或返回主菜单。暂停期间棋盘、落块和计时全部冻结。

界面文字使用 Windows 自带的简体中文字体（优先 SimHei，其次 Microsoft YaHei / SimSun）。

完整水平层（25 格）锁定后立即消除，上方方块整体下落；一次可消 1–4 层。三档难度只改变自然下落间隔曲线（初始 1.0s / 0.6s / 0.35s，随等级缩短，最低 0.05s），规则与计分一致。限时模式在倒计时归零时立即结算，当前未锁定落块不计入成绩；顶出会提前结束本局。暂停菜单中的“设置”入口目前为占位页，完整设置界面将在后续版本提供。

速度曲线参数位于 `tetris3d/rules/difficulty.py`：`DEFAULT_DIFFICULTY_CURVES` 定义各难度默认曲线，`FallSpeedCurve` 可配置初始间隔、等级缩放与下限；也可通过 `GameSession(difficulty_curves=...)` 覆盖指定难度。

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m mypy
```
