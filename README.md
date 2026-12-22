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

控制：`W`/`S` 沿深度前后移动，`A`/`D` 沿宽度左右移动；`Q`/`E` 绕竖轴（Z）旋转，`R`/`F` 绕左右轴（X）旋转，`T`/`G` 绕前后轴（Y）旋转；按住左 Shift 软降，空格硬降，`C` 暂存，`P`/`Esc` 暂停或继续。按 `1`/`2`/`3` 或点击右下角按钮切换简单/普通/困难并开始新一局。

模式与限时：`0` 或 `ENDLESS` 按钮切换无尽模式；`4`/`5`/`6`/`7` 或对应按钮选择 60/120/180/300 秒限时；`8` 或点击输入框输入 10–3600 秒自定义整数并按 Enter/`START` 开始。范围外或非整数输入会被拒绝并显示提示。

HUD 显示分数、等级、累计消层数、连击数与本次连击加分、当前难度、用时/倒计时，以及下一个方块的 3D 预览。完整水平层（25 格）锁定后立即消除，上方方块整体下落；一次可消 1–4 层。三档难度只改变自然下落间隔曲线（初始 1.0s / 0.6s / 0.35s，随等级缩短，最低 0.05s），规则与计分一致。限时模式在倒计时归零时立即结算，当前未锁定落块不计入成绩；顶出会提前结束本局；暂停期间棋盘、落块和计时全部冻结。

速度曲线参数位于 `tetris3d/rules/difficulty.py`：`DEFAULT_DIFFICULTY_CURVES` 定义各难度默认曲线，`FallSpeedCurve` 可配置初始间隔、等级缩放与下限；也可通过 `GameSession(difficulty_curves=...)` 覆盖指定难度。

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m mypy
```
