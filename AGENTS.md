# Blender Agent 操作说明

在仓库根目录操作。先确认用户指定的图片或 Blender 场景。用户要查看现有结果时优先读取 `examples/` 或 `checks/`，避免覆盖未归档的成果。

1. 用 `./run.sh "输入路径"` 生成本地结果。省略路径会使用 P30W 示例图片。退出码非零时停止发布并报告错误。
2. 运行 `python3 -B verify.py`，核对当前源文件和结果。打开 `checks/source.png` 和 `checks/returned.png` 查看画面，确认这两张图是本次指定的内容。不要把面积缩放描述为 AI 修复。
3. 如需保存在本机，用 `python3 -B publish.py 新名称` 导出。仅在用户明确要求发布至 GChiender/Blender_Agent 时使用 `python3 -B publish.py 新名称 --push`。该命令会直接导出、提交、推送和回读，无需先执行本地导出。
4. 对已发布示例运行 `python3 -B verify.py --example 新名称`。向用户返回仓库、示例和已核对的提交链接。

不得把原始工程、私有素材目录、模型权重、凭据或本地日志纳入提交。若名称已存在，选择新名称。若分支分叉或存在其他改动，保留现场，先查明情况。禁止强制推送。
