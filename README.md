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

控制：`W`/`S` 沿深度前后移动，`A`/`D` 沿宽度左右移动；`Q`/`E` 绕竖轴（Z）旋转，`R`/`F` 绕左右轴（X）旋转，`T`/`G` 绕前后轴（Y）旋转；按住左 Shift 软降，空格硬降，`C` 暂存。HUD 显示下一个方块与暂存方块的 3D 预览。

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m mypy
```
