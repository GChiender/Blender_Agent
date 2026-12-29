# 菊花一元的雨珠与反射

本地建模练习使用原有 2001 年菊花一元工程。原始模型和渲染输出留在工程外的本机素材目录。脚本可在 Blender 4.5.18 LTS 后台运行。输入要求包含约定的对象名、原有九个静态视图和六张内嵌贴图。

## 复现

将环境变量 `COIN_SCENE` 指向自己的兼容工程。脚本按名称访问“菊花一元 · 2001”，要求币体有 3,350,482 个顶点、三种材质，并包含原有的灯组、远景集合和雨滴材质。只有满足这些条件才适合直接运行。其他场景可参考射线定位与灯光分帧的方法。

在本仓库根目录执行，输出位置需要可写且文件名未占用。原工程没有被分发到仓库中。

```bash
set -eu
study="$PWD/studies/coin-rain"
original="${COIN_SCENE:?请先指定有权使用且符合下述约束的源场景的绝对路径}"
out="$(mktemp -d)"
blender -b --factory-startup --disable-autoexec --offline-mode "$original" --python-exit-code 1 -P "$study/rain.py" -- "$out/rain.blend"
blender -b --factory-startup --disable-autoexec --offline-mode "$out/rain.blend" --python-exit-code 1 -P "$study/inspect_scene.py" -- "$out/scene.json"
blender -b --factory-startup --disable-autoexec --offline-mode "$out/rain.blend" --python-exit-code 1 -P "$study/stills.py" -- "$out/images" 75 22
printf '%s\n' "$out"
```

[建模](rain.py)使用本地 BVH 射线确定球冠接触位置，保留接触圈的少量内嵌。按金属度将 Bump 强度从 0.71 映射至 0.27。仅第 2、4、7 帧将面灯绕币心旋转 19°。仅第 5 帧启用单面光卡并调整边铭焦点。正面雨珠只在第 1、3、8、9、10、11 帧启用。第 10、11 帧是新增微距视图。

[回读](inspect_scene.py)核验币体顶点与面连接、边邻面方向、图像摘要、机位、灯位和水珠几何。脚本要求传入全新的 JSON 路径。[渲染](stills.py)的末两个参数为分辨率百分比和 Cycles 采样上限，分别生成四个对照视图与两个新微距。任何已有视图均保留原机位。该工程只含独立静帧，未进行流体演算或实物测量。

## 方法来源

- [Infinigen 的轮廓连接](https://github.com/princeton-vl/infinigen/blob/3a33ea7191a9cece395eb572ee6136643b3c2a80/src/infinigen/assets/utils/mesh.py#L42-L89)启发了球冠分圈、连接、封口。圆弧、底部和接触采样由本项目实现。
- [AnyScene 的放置验证](https://github.com/apekshik/anyscene/blob/88c1daf0b47b122359c357eb502cfc1b960609a5/scenes/hk-dai-pai-dong/scripts/validate.py#L23-L108)启发了轮廓预筛和求值后网格检查。
- [Forma 的网格不变量](https://github.com/wrong-nebula/sculta/blob/afa9ca56b33616542f741b6ebda256ad27cc92d1/crates/forma-core/src/invariants.rs#L155-L365)提供了边界、绕向和有符号体积的检查思路。
- [MCP for Blender 的场景快照](https://github.com/ahujasid/mcp-for-blender/blob/ed60f22a78d1a30e57178622092dcb6bda0fa9e6/addon.py#L2308-L2362)启发了场景改前与改后记录。这里使用本地脚本，无需启动 MCP 服务或加载外部插件。
