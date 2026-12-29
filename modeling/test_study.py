"""Exercise the public study command from a different working directory."""

from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def run_study(args, cwd, *, wrapper=False, hide_blender=False):
    command = (
        [str(ROOT / "photo_examples/rebuild.sh")]
        if wrapper
        else [sys.executable, "-B", str(ROOT / "rebuild_study.py")]
    )
    env = dict(os.environ, PHOTO_PYTHON=sys.executable)
    if hide_blender:
        env["PATH"] = str(cwd)
    return subprocess.run(
        command + args,
        cwd=cwd,
        env=env,
        text=True,
        timeout=180,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


class Study(unittest.TestCase):
    @unittest.skipUnless(shutil.which("bash"), "Shell compatibility entry requires bash")
    def test_shell_builds_from_a_catalogue_id_and_reopens(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "蓝釉 梅瓶"
            result = run_study(
                ["vase", dest.name, "--resolution", "192", "--samples", "1"], td, wrapper=True
            )
            self.assertEqual(result.returncode, 0, result.stdout[-480:])
            report = json.loads((dest / "finished/report.json").read_bytes())
            self.assertEqual(report["object"]["met_id"], "52916")
            self.assertEqual([round(n) for n in report["glb"]["size_mm"]], [106, 106, 211])
            existing = (dest / "finished/model.blend").read_bytes()
            self.assertNotEqual(run_study(["bowl", dest.name], td, wrapper=True).returncode, 0)
            self.assertEqual((dest / "finished/model.blend").read_bytes(), existing)

    def test_photo_and_profile_create_verified_finished_directories(self):
        with tempfile.TemporaryDirectory() as td:
            for study, height in (("cup", 89), ("celadon", 164)):
                with self.subTest(study=study):
                    run = run_study([study, study, "--resolution", "160", "--samples", "1"], td)
                    self.assertEqual(run.returncode, 0, run.stdout[-480:])
                    d = Path(td) / study / "finished"
                    report = json.loads((d / "reopen.json").read_bytes())
                    self.assertEqual(round(report["glb"]["size_mm"][2]), height)
                    self.assertEqual(report["resolution"], [160, 160])
                    self.assertTrue((d / "profile.glb").is_file())
                    if study == "cup":
                        self.assertTrue((d.parent / "section.json").is_file())
                        self.assertTrue((d / "detail.png").is_file())

    def test_blender_failure_does_not_publish(self):
        with tempfile.TemporaryDirectory() as td:
            r = run_study(["red", "incomplete"], td, hide_blender=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse((Path(td) / "incomplete").exists())
