# 使用 Ursina 作为 3D 渲染引擎

游戏需要 Python 3D 渲染、可环绕相机、3D 方块与粒子、音频和 UI。决定采用 Ursina 8.3（基于 Panda3D），因为它把相机环绕、3D 实体、UI、音频和光照的起步成本压到最低。代价是受 Ursina API 约束，后续更换引擎有迁移成本。

## Considered Options

- 直接使用 Panda3D：控制力更强，但需要写更多底层代码。
- pygame-ce + PyOpenGL/moderngl：最灵活，但 3D 渲染、光照与文字 UI 基本要自己实现。
