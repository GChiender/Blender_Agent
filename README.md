# Blender Agent

把 Blender 的相机画面交给本机 ComfyUI 处理，再将返回的 PNG 打包进可以独立打开的 Blender 预览工程。也可以直接从一张 PNG 开始。默认在 CPU 上离线运行。

[查看原始渲染](examples/p30w/source.png) · [回传图](examples/p30w/returned.png) · [下载独立预览工程](examples/p30w/preview.blend) · [API 工作流](examples/p30w/workflow.json) · [验收记录](examples/p30w/result.json)

![P30W 展厅的 Blender 渲染图](examples/p30w/source.png)

## 这个示例做了什么

P30W 展厅用 Blender Cycles 渲染了 768 × 576 的测试帧。ComfyUI 依次执行 `LoadImage → ImageScale → SaveImage`，面积缩放后得到 384 × 288 的回传图。脚本检查所有像素，RGB 各通道与 2 × 2 像素均值的偏差最多为 1 个色阶，再移走外部 PNG，启动另一个 Blender 进程回读内嵌图片。

**当前版本用于验证图片往返和交付。** 测试帧使用 8 个采样，有可见颗粒。整个流程无需模型权重，未执行生成式修复、图片转三维或材质烘焙。预览文件里只有图片，原始机器人网格和源场景未随示例发布。

## 铜章腐蚀与三维力学仿真

[查看图表与复算说明](studies/copper-medallion/) · [力学云图](studies/copper-medallion/mechanics/力学云图.png) · [Blender 结果工程](studies/copper-medallion/力学结果.blend)

独立算例包含 24 组 PHREEQC 化学平衡计算、铜损失换算和三维有限元受压分析。克隆后可直接用浏览器打开 `studies/copper-medallion/仿真结果.html`，无需启动 ComfyUI。材料、载荷和腐蚀电流为假设工况。

## 快速开始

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

## 交给 Agent 发布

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
