# Blender Agent

## 幻影 VIII Series II · Heritage

[![幻影停在草坪上，天空、树线和邻车沿车身形成连续反光](studies/phantom-heritage/images/daylight.jpg)](studies/phantom-heritage/images/daylight.jpg)

[打开 28 个机位与测量表](studies/phantom-heritage/README.md) · [查看四门运动](studies/phantom-heritage/Phantom_VIII_daylight.mp4) · [重建可编辑场景](modeling/heritage_workshop.py) · [运行 LangGraph 检查](modeling/README.md)

| 格栅内折面 | 进气口与下唇 | 翼子板与风挡 |
| --- | --- | --- |
| [![格栅](studies/phantom-heritage/images/brightwork.jpg)](studies/phantom-heritage/images/brightwork.jpg) | [![进气口](studies/phantom-heritage/images/intake.jpg)](studies/phantom-heritage/images/intake.jpg) | [![车身反射](studies/phantom-heritage/images/wing.jpg)](studies/phantom-heritage/images/wing.jpg) |

在固定的 4810 × 2743 实拍机位，两次完整渲染都收复了前版回退的 13 处。轮胎、轮圈、座舱和门内饰保留 Parade 的几何与材质。**布光会改变轮圈上的倒影**，相对 Parade，首张有 11 个轮区偏差增大，复渲有 12 个。20 个轮区仍全部优于 Touring。

下载[整库 ZIP](https://github.com/GChiender/Blender_Agent/archive/refs/heads/main.zip) 并解压，或从 Git 克隆。安装 Blender 4.5 LTS 和 Python 3.10 以上版本后，在仓库根运行以下命令。高清模式会向 Poly Haven 请求约 229 MB 的 CC0 贴图。高清重建复现了全部 13 处改善。去掉 `--download` 可离线组装轻量预览，这一版复现 8 处。两种方式都需要新的输出目录。

```bash
python3 -IB modeling/heritage_workshop.py --build --download --out ../phantom-heritage
```

打开输出中的 `Phantom_VIII.blend`。车门动画在第 1 至 192 帧。只想看同机位对比时，直接打开[当前版](studies/phantom-heritage/images/daylight.jpg)和[前版](studies/phantom-parade/images/daylight.jpg)。

## 幻影 VIII Series II · Parade

[![标轴幻影后排，双道酒红皮革、星空顶与扶手控制](studies/phantom-parade/images/portrait.jpg)](studies/phantom-parade/README.md)

[打开图册与实拍来源](studies/phantom-parade/README.md)　·　[下载可编辑摄影棚工程](studies/phantom-parade/Phantom_Parade.blend)　·　[四门巡游 MP4](studies/phantom-parade/Phantom_VIII_daylight.mp4)

| 前轮胎肩与胎侧 | 轮心盖和镶边 | 驾驶位与三联表 |
| --- | --- | --- |
| [![轮胎](studies/phantom-parade/images/wheel.jpg)](studies/phantom-parade/images/wheel.jpg) | [![轮心盖](studies/phantom-parade/images/hub-detail.jpg)](studies/phantom-parade/images/hub-detail.jpg) | [![驾驶位](studies/phantom-parade/images/cockpit.jpg)](studies/phantom-parade/images/cockpit.jpg) |

[LangGraph 建模检查](modeling/README.md)在 Parade 版本中用了 38 个车辆专项。用[轮区回放](studies/phantom-parade/review.py)比较同一实拍下的前后胎、轮心盖和轮圈。原来退步的五处都已回升，机位与材质推定见图册。上一版 [Touring](studies/phantom-touring/README.md) 仍可独立打开。

## 馆藏器物图录

从馆藏照片和毫米尺寸重建九件器物，另附一件原创青釉瓶。每件都有可编辑的 Blender 场景、独立 GLB 模型和渲染图。图录把照片能支持的细节与建模时的推定分开列出。

**[下载完整项目 ZIP](https://github.com/GChiender/Blender_Agent/archive/refs/heads/main.zip)**　解压后双击 [gallery/index.html](gallery/index.html)。保留整个 `gallery` 目录即可离线浏览，无需安装 Blender。GitHub 文件页显示 HTML 源码，交互功能在本地浏览器运行。

[![器物图录的桌面界面，展示铜红釉瓶、实物依据、建模方法和十件展品的切换入口](gallery/preview.png)](gallery/README.md)

在「原图对照」里可放大馆方照片和渲染图。在「三维模型」里拖动旋转、滚轮缩放，或切换线框看器形。网页光照独立于 Blender，细部反射与表面凹凸以渲染图为准。

| 器物 | 复建代号 | 观察重点 | 文件 |
| --- | --- | --- | --- |
| [铜红釉瓶](gallery/assets/red/profile.png) | `red` | 口沿渐白、瓶颈与肩腹交界 | [工程](gallery/assets/red/profile.blend) · [模型](gallery/assets/red/profile.glb) |
| [黑釉高足杯](gallery/assets/cup/profile.png) | `cup` | 微撇口、内外釉色、高足 | [工程](gallery/assets/cup/profile.blend) · [模型](gallery/assets/cup/profile.glb) |
| [青釉双弦纹瓶](gallery/assets/celadon/profile.png) | `celadon` | 可编辑的双弦纹、开片和露胎 | [工程](gallery/assets/celadon/profile.blend) · [模型](gallery/assets/celadon/profile.glb) |
| [天蓝釉小梅瓶](gallery/assets/vase/hero.png) | `vase` | 小口、肩腹转折与双面卷纹 | [工程](gallery/assets/vase/model.blend) · [模型](gallery/assets/vase/model.glb) |
| [建窑兔毫盏](gallery/assets/bowl/hero.png) | `bowl` | 口沿、放射状釉纹和圈足 | [工程](gallery/assets/bowl/model.blend) · [模型](gallery/assets/bowl/model.glb) |
| [青铜觚](gallery/assets/gu/hero.png) | `gu` | 喇叭口、扉棱、浅浮雕与铜绿 | [工程](gallery/assets/gu/model.blend) · [模型](gallery/assets/gu/model.glb) |
| [良渚玉璧](gallery/assets/jade/hero.png) | `jade` | 正反面黄褐斑、偏心通孔 | [工程](gallery/assets/jade/model.blend) · [模型](gallery/assets/jade/model.glb) |
| [褐釉执壶](gallery/assets/ewer/hero.png) | `ewer` | 肩部转折、壶柄与中空壶嘴 | [工程](gallery/assets/ewer/model.blend) · [模型](gallery/assets/ewer/model.glb) |
| [带盖罐](gallery/assets/jar/hero.png) | `jar` | 腹部细棱、盖钮和开盖视角 | [工程](gallery/assets/jar/model.blend) · [模型](gallery/assets/jar/model.glb) |
| [竹节壶](gallery/assets/bamboo/hero.png) | `bamboo` | 束竹凹槽、两面彩绘与枝形钮 | [工程](gallery/assets/bamboo/model.blend) · [模型](gallery/assets/bamboo/model.glb) |

### 复建前六件

需要 Python 3.10 或更高版本，以及能在命令行调用的 Blender。已在 Blender 4.5.18 LTS 测试。照片拟合的 `red` 和 `cup` 另需在运行命令的 Python 中安装 NumPy 和 Pillow。其余四件使用 Blender 自带的 NumPy。以下命令从仓库根目录运行。

```bash
python3 -B rebuild_study.py gu work/bronze
```

将 `gu` 换成表中前六件的任一代号，每次指定新目录。快速试跑可追加 `--resolution 256 --samples 2`。完整结果位于 `work/bronze/finished/`。程序会在新进程重开工程，再导入 GLB 核对尺寸。报告为 `report.json` 或 `reopen.json`。

- [换一张照片](photo_examples/README.md)需要标出参考行和近似半径，用已知尺寸标定轮廓。
- [输入毫米截面](modeling/README.md)可修改器壁厚度、足和口沿，再用回转修改器生成器身。
- [校正器形和装饰](calibration/README.md)从空场景建立器身、贴饰或浮雕，生成独立场景和近景。
- [图录说明与馆藏来源](gallery/README.md)列出馆藏照片的出处和本地验证命令。

### 复建玉璧、执壶、带盖罐和竹节壶

[建模脚本](edition03/build_edition03.py)与 [14 张馆藏照片](edition03/references/)随仓库提供。已在 Windows 的 Blender 5.3.1 上逐件测试。每次运行选择一个代号 `jade`、`ewer`、`jar` 或 `bamboo`，并给出一个新的绝对输出路径。以下命令从仓库根目录运行。

Windows PowerShell

```powershell
& "$Env:ProgramFiles\Blender Foundation\Blender 5.3\blender.exe" --background --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 --python edition03/build_edition03.py -- (Join-Path $PWD 'work\jade') jade
```

Bash（已将 Blender 加入 PATH）

```bash
blender --background --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 --python edition03/build_edition03.py -- "$PWD/work/jade" jade
```

打开输出目录里的 `model.blend` 可编辑器物。`model.glb` 用于三维预览，`hero.png`、`detail.png` 和第三张视角图用于对照。脚本输出的 `report.json` 记录本次建模参数和外包尺寸。图录中的发布报告另含重开工程和导入 GLB 的测量结果及文件摘要。若要分享自己的工程，请先检查文件路径和元数据。

模型供外观研究和讲解使用。尺寸检查比较建模输入和输出网格。单张照片无法确定内腔、背面和真实材料成分，程序釉面与锈层也不代表对原器的材料检测。

## Blender 与 ComfyUI 图片往返

把 Blender 的相机画面交给本机 ComfyUI 处理，再将返回的 PNG 打包进可以独立打开的 Blender 预览工程。也可以直接从一张 PNG 开始。默认在 CPU 上离线运行。

[查看原始渲染](examples/p30w/source.png) · [回传图](examples/p30w/returned.png) · [下载独立预览工程](examples/p30w/preview.blend) · [API 工作流](examples/p30w/workflow.json) · [验收记录](examples/p30w/result.json)

![P30W 展厅的 Blender 渲染图](examples/p30w/source.png)

### 这个示例做了什么

P30W 展厅用 Blender Cycles 渲染了 768 × 576 的测试帧。ComfyUI 依次执行 `LoadImage → ImageScale → SaveImage`，面积缩放后得到 384 × 288 的回传图。脚本检查所有像素，RGB 各通道与 2 × 2 像素均值的偏差最多为 1 个色阶，再移走外部 PNG，启动另一个 Blender 进程回读内嵌图片。

**P30W 示例用于验证图片往返和交付。** 测试帧使用 8 个采样，有可见颗粒。这个示例无需模型权重，未执行生成式修复、图片转三维或材质烘焙。预览文件里只有图片，原始机器人网格和源场景未随示例发布。

## 雨后菊花一元

[建模与复核脚本](studies/coin-rain/)使用已有的菊花一元场景创建静帧副本，保留币体网格，为浮雕贴合水珠、调整分区微凹凸与边铭反射，新增两个微距视图。原始工程与渲染图留在本机。

## 铜章腐蚀与三维力学仿真

[查看图表与复算说明](studies/copper-medallion/) · [力学云图](studies/copper-medallion/mechanics/力学云图.png) · [Blender 结果工程](studies/copper-medallion/力学结果.blend)

独立算例包含 24 组 PHREEQC 化学平衡计算、铜损失换算和三维有限元受压分析。克隆后可直接用浏览器打开 `studies/copper-medallion/仿真结果.html`，无需启动 ComfyUI。材料、载荷和腐蚀电流为假设工况。

## 运行 ComfyUI 示例

只检查仓库里的示例时，使用 Python 3.11 即可。

```bash
git clone https://github.com/GChiender/Blender_Agent.git
cd Blender_Agent
python3 -B verify.py --example p30w
```

实际运行在 Linux 上测试，使用 Blender 4.5.18 LTS、[ComfyUI 0.49.0](https://github.com/Comfy-Org/ComfyUI/tree/v0.49.0) 及其 Python 环境。请先准备好该版本的运行依赖，包含 CPU 版 PyTorch、NumPy、Pillow、psutil 和 requests。脚本不安装依赖，也不下载模型。

```bash
# 替换为本机路径。若 Blender 已在 PATH 上，可省略第一行。
export BLENDER_BIN=/path/to/blender
export COMFYUI_DIR=/path/to/ComfyUI
export BLENDER_AGENT_PYTHON=/path/to/ComfyUI/.venv/bin/python

# 用已提交的 PNG 复现缩放与打包
./run.sh
python3 -B verify.py
"$BLENDER_BIN" checks/preview.blend
```

如需从自己的 Blender 工程开始，使用 `./run.sh "/path/to/scene.blend"`。场景需有活动相机。脚本用 CPU 渲染当前帧，保留画面比例，长边设为 768 像素。输入工程只读。已有图片可用 `./run.sh "/path/to/image.png"`，输入要求为 8 位 RGB、无透明度和 ICC 配置，宽和高均为 4 到 4096 之间的偶数。

脚本使用独立临时目录，只监听本机回环的动态端口，关闭第三方节点、付费节点和自动启动浏览器。通过[本机 API](https://docs.comfy.org/development/comfyui-server/comms_routes)传图、排队、查任务并回收图片。执行结束会停止临时服务。每次成功运行刷新 `checks/`，失败时请先查看退出状态，防止取到上一次的结果。

## 导出与发布 ComfyUI 示例

`./run.sh` 只在本地运行。发布前先检查 `checks/source.png` 与 `checks/returned.png` 的画面，确认两张图片都允许公开。PNG 文本清理不会遮挡画面中的文字或标识。

只有需要导出时才运行以下两种方式中的一种。导出依赖 Python 3.11 和 `zstd`。每次选择新的示例名，已有目录不会覆盖。

```bash
# 仅导出到本地 examples/study-01
python3 -B publish.py study-01

# 或者，明确将本次结果提交并推送到本公开仓库
python3 -B publish.py study-02 --push
```

公开发布需要有权限的 Git 登录、干净的 main 分支及与远端一致的历史。脚本只提交本次的两张 PNG、工作流、独立预览和公开摘要。原始场景、原始日志、本机详细结果和模型目录都留在本机。推送后回读远端提交号。若推送失败，先检查本地提交和远端历史，避免重复提交或强制推送。

[Agent 操作说明](AGENTS.md) · [本地执行脚本](run.sh) · [发布脚本](publish.py)
