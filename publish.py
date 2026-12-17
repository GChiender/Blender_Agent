"""Export a verified run. Network publication requires the explicit --push flag."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from verify import ROOT, FILES, verify, require

REMOTE = "https://github.com/GChiender/Blender_Agent.git"


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, text=True, stdout=subprocess.PIPE,
                          check=True).stdout.strip()


def check_destination():
    require(git("remote", "get-url", "--push", "--all", "origin") == REMOTE,
            "请核对目标 GitHub 仓库")
    require(git("branch", "--show-current") == "main", "请使用 main 分支")
    require(not git("status", "--porcelain"), "存在未提交的改动，请先检查")
    head = git("rev-parse", "HEAD")
    require(git("ls-remote", REMOTE, "refs/heads/main").split()[:1] == [head],
            "远端与本地进度不同，请先核对历史")


def subset(fields, names):
    return {key: fields[key] for key in names.split() if key in fields}


def export(dest):
    checks = ROOT / "checks"
    report = verify(checks)
    # Keep the public record independent of paths, machine and API request IDs.
    public = subset(report, "status ai_inference elapsed_s files area_scale_max_error")
    public["source_unchanged"] = True
    public["server"] = subset(report["server"], "version device offline stopped port_released "
                              "temporary_directory_removed custom_nodes_disabled partner_nodes_disabled "
                              "port_owner_verified")
    public["render"] = subset(report["render"], "blender mode engine device samples denoising size")
    public["comfy"] = subset(report["comfy"], "status uploaded_sha256 downloaded_sha256 nodes")
    public["preview"] = subset(report["preview"], "blender packed_sha256 size reopened_without_png "
                               "image_editor scene_objects")
    with tempfile.TemporaryDirectory(dir=checks) as scratch:
        stage = Path(scratch) / "example"
        stage.mkdir()
        for name in FILES:
            shutil.copyfile(checks / name, stage / name)
        (stage / "result.json").write_text(json.dumps(public, indent=2) + "\n", encoding="utf-8")
        verify(stage, public=True)
        # Also inspect the decompressed Blender container, not just its header.
        blend = subprocess.check_output(["zstd", "-dc", str(stage / "preview.blend")])
        require(blend.startswith(b"BLENDER"), "非预期的 Blender 文件")
        for content in [blend, *((stage / f).read_bytes() for f in (*FILES, "result.json"))]:
            for pattern in [b"/home/", b"/Users/", b"/root/", b"/mnt/", b"\\Users\\",
                            b"PRIVATE KEY-----", b"ghp_", b"github_pat_"]:
                require(pattern not in content, "发现本地路径或敏感信息，请检查")
        require(not os.path.lexists(dest), "此示例名称已存在，请换一个名称")
        stage.rename(dest)


def main():
    parser = argparse.ArgumentParser(description="导出上一次成功运行的两张图片、工作流、独立预览和摘要")
    parser.add_argument("name", help="新的示例目录名")
    parser.add_argument("--push", action="store_true", help="明确公开发布到 GChiender/Blender_Agent")
    args = parser.parse_args()
    require(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", args.name), "请使用小写字母、数字、连字符或下划线")
    examples = ROOT / "examples"
    require(not examples.is_symlink(), "examples 不能是软链接")
    examples.mkdir(exist_ok=True)
    dest = examples / args.name
    if args.push:
        check_destination()
    lock = os.open(ROOT / "checks", os.O_DIRECTORY | os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        export(dest)
    finally:
        os.close(lock)
    print("已导出", dest.relative_to(ROOT))
    if not args.push:
        return
    files = [str((dest / name).relative_to(ROOT)) for name in (*FILES, "result.json")]
    git("add", "--", *files)
    require(set(git("diff", "--cached", "--name-only").splitlines()) == set(files),
            "暂存区与本次导出不一致")
    git("commit", "-m", "Add verified Blender preview for " + args.name, "--", *files)
    git("push", "origin", "HEAD:refs/heads/main")
    sha = git("rev-parse", "HEAD")
    require(git("ls-remote", REMOTE, "refs/heads/main").split()[:1] == [sha], "远端回读不符")
    print(REMOTE.removesuffix(".git") + "/commit/" + sha)


if __name__ == "__main__":
    main()
