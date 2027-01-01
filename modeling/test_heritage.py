"""Exercise the actual command line without opening an interactive application."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ENTRY = HERE / "heritage_workshop.py"
STUDY = HERE.parent / "studies" / "phantom-heritage"


def call(*args):
    return subprocess.run(
        [sys.executable, "-IB", str(ENTRY), *map(str, args)],
        capture_output=True, text=True, timeout=120,
    )


class Exterior(unittest.TestCase):
    def test_public_wheel_and_body_replay(self):
        entry = STUDY / "review.py"
        self.assertTrue(entry.is_file())
        replay = runpy.run_path(str(entry))
        old = replay["run"](previous=True)
        now = replay["run"]()
        self.assertEqual(old["decision"], "repair")
        self.assertEqual(len(old["comparison"]["unresolved"]), 13)
        self.assertEqual(now["decision"], "collect")
        body, wheel = now["comparison"], now["wheel_comparison"]
        self.assertFalse(body["pixels_checked"] or wheel["pixels_checked"])
        self.assertEqual(len(body["regions"]), 34)
        self.assertEqual(body["targets"], old["comparison"]["unresolved"])
        self.assertEqual(body["recovered"], body["targets"])
        self.assertFalse(body["unresolved"] or body["new_regressions"] or body["missing"])
        self.assertEqual(len(wheel["no_worse_than_prior"]), 20)
        self.assertEqual(len(wheel["protected_recovered"]), 5)
        self.assertFalse(wheel["protected_unresolved"] or wheel["missing"])
        self.assertFalse(now["retention_review"]["missing"] or now["retention_review"]["failed"])
        for label in body["targets"]:
            self.assertIn("optics", body["regions"][label])

    def test_real_lighting_stations_require_independent_checks(self):
        api = runpy.run_path(str(HERE / "quality_graph.py"))
        decide = api["graph"].invoke
        book = decide({"asset":"car", "motion": True})
        expected = {
            "light_readback": ("light", ["main","alternate","wing_reflection"]),
            "return_clearance": ("views", ["main","opened","rear","seat"]),
            "vane_separation": ("material", ["main","brightwork"]),
            "air_path": ("inlet", ["main","intake_detail","lamp"]),
            "repeat_frame": ("registration", ["main","alternate"]),
            "wheel_isolation": ("wheel", ["main","wheel","tread","rear_wheel"]),
        }
        for name, (rule, views) in expected.items():
            with self.subTest(detail=name):
                self.assertIn(name, book["fieldwork"])
                entry = book["fieldwork"][name]
                self.assertEqual(entry["views"], views)
                self.assertEqual(entry["rule"], rule)
                base = {key: [dict(tested=1,bad=0,note="fixture")] for key in book["rules"]}
                request = dict(asset="car", motion=True, observations=base, details=[name])
                missing = decide(request)
                self.assertEqual(missing["missing"], [rule])
                base[rule].append(dict(detail=name,tested=1,bad=1,note="fixture",
                                       objects={"shade":dict(tested=1,bad=1)}))
                revisit = decide(request)
                self.assertEqual(revisit["decision"], "repair")
                self.assertIn(entry["repair"], revisit["actions"][0]["instruction"])
        self.assertFalse(decide({"asset": "coin"})["fieldwork"])

    def test_study_surfaces_missing_or_regressed_measurements(self):
        import contextlib
        import copy
        import io
        from unittest.mock import patch

        entry = STUDY / "review.py"
        cli = runpy.run_path(str(entry))
        api = cli["API"]
        read = api["read_json"]
        data = read(STUDY / "measurements.json")

        def invoke(values, *args):
            def load(path):
                if path == STUDY / "measurements.json":
                    if values is None:
                        raise FileNotFoundError("only historical data available")
                    return copy.deepcopy(values)
                return read(path)

            out = io.StringIO()
            with patch.dict(api, {"read_json": load}), patch.object(sys, "argv", [str(entry), *args]):
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    code = cli["main"]()
            return code, out.getvalue()

        missing = copy.deepcopy(data)
        del missing["exterior"]["后侧窗"], missing["wheels"]["bead"], missing["retention"]["seat_contact"]
        code, text = invoke(missing)
        self.assertEqual(code, 2)
        for name in ("后侧窗", "bead", "seat_contact", "无法判定"):
            self.assertIn(name, text)
        self.assertNotIn("新增退步 0", text)
        code, text = invoke(missing, "--json")
        self.assertEqual(code, 2)
        self.assertIn("后侧窗", json.loads(text)["comparison"]["missing"])
        worse = copy.deepcopy(data)
        worse["exterior"]["后侧窗"] = [255., 255., 255.]
        code, text = invoke(worse)
        self.assertEqual(code, 1)
        self.assertIn("[返工] 后侧窗", text)
        bad = copy.deepcopy(data)
        row = bad["retention"]["wheel"]
        row["bad"] = row["objects"]["wheels"]["bad"] = 1
        code, text = invoke(bad)
        self.assertEqual(code, 1)
        self.assertIn("保留检查失败", text)
        code, text = invoke(None, "--previous")
        self.assertEqual(code, 0)
        self.assertIn("[返工] 车顶", text)
        code, text = invoke(data, "--all", "--detail")
        self.assertEqual(code, 0)
        self.assertIn("严格改善 13 / 13", text)
        self.assertIn("复拍", text)

    def test_independent_repeat_and_fixed_car_lighting(self):
        entry = STUDY / "review.py"

        def study(*args):
            return subprocess.run(
                [sys.executable, "-IB", str(entry), "--json", *args],
                capture_output=True, encoding="utf-8", timeout=90,
            )

        again = study("--repeat")
        self.assertEqual(again.returncode, 0, again.stderr[-450:])
        replay = json.loads(again.stdout)
        one = runpy.run_path(str(entry))["run"]()
        self.assertEqual(replay["comparison"]["recovered"], one["comparison"]["targets"])
        self.assertFalse(replay["comparison"]["pixels_checked"])
        self.assertNotEqual(one["comparison"]["regions"]["中部网孔 P95"]["main"],
                            replay["comparison"]["regions"]["中部网孔 P95"]["main"])
        self.assertEqual(len(replay["wheel_comparison"]["weaker_than_anchor"]), 12)
        paired = study("--lighting")
        self.assertEqual(paired.returncode, 0, paired.stderr[-450:])
        result = json.loads(paired.stdout)
        self.assertEqual(len(result["wheel_comparison"]["weaker_than_anchor"]), 11)
        rows = result["lighting_control"]
        self.assertEqual(len(rows), 20)
        for name, row in rows.items():
            self.assertAlmostEqual(row["heritage"], one["wheel_comparison"]["regions"][name]["main_error"])
            self.assertAlmostEqual(row["repeat"], replay["wheel_comparison"]["regions"][name]["main_error"])
            self.assertAlmostEqual(row["old_light"] - row["parade"], row["control_change"])
        self.assertAlmostEqual(max(abs(v["control_change"]) for v in rows.values()), 0.01425778, places=6)
        self.assertAlmostEqual(max(v["heritage"] - v["parade"] for v in rows.values()), 0.430892, places=4)
        self.assertNotEqual(study("--previous", "--lighting").returncode, 0)

    def test_full_resolution_is_explicit_and_validates_the_entire_set(self):
        with tempfile.TemporaryDirectory() as root:
            dest = Path(root) / "my-park"
            base = call("--plan", "--out", dest, "--json")
            self.assertEqual(base.returncode, 0)
            self.assertNotIn("environment", json.loads(base.stdout))
            enabled = call("--plan", "--download", "--out", dest, "--json")
            self.assertEqual(enabled.returncode, 0, enabled.stderr[-300:])
            manifest = json.loads(enabled.stdout)["environment"]
            self.assertEqual(manifest["mode"], "download")
            self.assertEqual(manifest["bytes"], 229331274)
            self.assertEqual(len(manifest["files"]), 3)
            self.assertFalse(dest.exists())
            self.assertEqual(list(Path(root).iterdir()), [])
            for action in ("--plan", "--build"):
                missing = call(action, "--textures", root, "--out", dest, "--blender", "no-such-blender")
                self.assertEqual(missing.returncode, 2)
                self.assertIn("cloudy_vondelpark_8k.hdr", missing.stderr)
                self.assertFalse(dest.exists())
            stub = Path(root) / "cloudy_vondelpark_8k.hdr"
            stub.write_bytes(b"incomplete")
            bad = call("--build", "--textures", root, "--out", dest)
            self.assertEqual(bad.returncode, 2)
            self.assertIn(stub.name, bad.stderr)
            self.assertFalse(dest.exists())
            ambiguous = call("--build", "--textures", root, "--download", "--out", dest)
            self.assertEqual(ambiguous.returncode, 2)
            self.assertEqual(stub.read_bytes(), b"incomplete")
            self.assertFalse(dest.exists())

    def test_light_repair_covers_packed_environment(self):
        api = runpy.run_path(str(HERE / "quality_graph.py"))
        decide = api["graph"].invoke
        request = dict(asset="car", details=["light_readback"], motion=True)
        plan = decide({"asset": "car", "motion": True})
        rows = {key: [dict(tested=1, bad=0, note="test scene")] for key in plan["rules"]}
        rows["light"].append(dict(detail="light_readback", tested=3, bad=1, note="wrong sky",
                                  objects={"world": dict(tested=3, bad=1)}))
        result = decide(dict(request, observations=rows))
        self.assertEqual(result["decision"], "repair")
        self.assertIn("分辨率", result["actions"][0]["instruction"])
        self.assertIn("色彩空间", result["fieldwork"]["light_readback"]["check"])
        self.assertIn("打包", result["fieldwork"]["light_readback"]["check"])

    def test_outdoor_plan_and_glossy_neighbour(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = call("--plan", "--json", "--out", Path(tmp) / "car")
            self.assertEqual(r.returncode, 0, r.stderr[-200:])
            book = json.loads(r.stdout)
            self.assertIn("neighbour_sha256", book)
            self.assertEqual(book["neighbour_sha256"], "1722c9356d8504aa1e8036d1704dbfc065bcfac15a7ffca26c7c260708114d8e")
            self.assertEqual(book["neighbour_sha256"], hashlib.sha256((STUDY / "Pearl.blend").read_bytes()).hexdigest())
        api = runpy.run_path(str(HERE / "quality_graph.py"))
        photo = api["graph"].invoke({"asset": "car", "motion": True})
        self.assertIn("邻车", photo["fieldwork"]["light_readback"]["check"])
        self.assertIn("滤波", photo["fieldwork"]["repeat_frame"]["repair"])

    def test_transfer_to_disk_without_hardlinks(self):
        import errno
        from unittest.mock import patch

        launcher = runpy.run_path(str(ENTRY))
        self.assertIn("transfer", launcher)
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "scene.blend"
            target = source.with_name("copy.blend")
            source.write_bytes(bytes(range(256)) * 5000)
            with patch("os.link", side_effect=OSError(errno.EOPNOTSUPP, "links unavailable")):
                launcher["transfer"](source, target)
                self.assertEqual(source.read_bytes(), target.read_bytes())
                target.write_bytes(b"other work")
                with self.assertRaises(FileExistsError):
                    launcher["transfer"](source, target)
                self.assertEqual(target.read_bytes(), b"other work")
            self.assertEqual(source.read_bytes(), bytes(range(256)) * 5000)

    def test_resolve_recipe_without_writing_or_rendering(self):
        self.assertTrue(ENTRY.is_file(), "Missing command for assembling the car in the field")
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "target"
            r = call("--plan", "--out", folder, "--json")
            self.assertEqual(r.returncode, 0, r.stderr[-350:])
            self.assertFalse(folder.exists())
            p = json.loads(r.stdout)
            self.assertEqual(p["stage"], "park")
            self.assertEqual(p["park_sha256"], "2ef8dc840aff1dc60784f879087a60ff9018449dd4bc9874d7b79abef326b60c")
            self.assertEqual(p["input_sha256"], "8cfd5ccba92f5179d903d5e0cb7fe7a6e8c1b7093be370faccd62a0f0152a3cd")
            self.assertEqual(p["frame"], 1)
            self.assertEqual(p["active_camera"], "D1")
            self.assertEqual(p["pixels"], [4810, 2743])

    def test_reject_unverified_input_and_conflicting_destination(self):
        self.assertTrue(ENTRY.is_file())
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            output = folder / "new"
            example = folder / "my.blend"
            example.write_bytes(b"BLENDER")
            r = call("--build", "--model", example, "--out", output)
            self.assertEqual(r.returncode, 2)
            self.assertIn("Parade", r.stderr)
            self.assertFalse(output.exists())
            r = call("--build", "--out", folder)
            self.assertEqual(r.returncode, 2)
            self.assertIn("新目录", r.stderr)
            self.assertEqual(list(folder.iterdir()), [example])
            self.assertEqual(example.read_bytes(), b"BLENDER")

    def test_park_assets_match_the_manifest(self):
        self.assertTrue(ENTRY.is_file())
        api = runpy.run_path(str(ENTRY))
        paths = api["validate_recipe"]()
        self.assertIn("park.py", paths)
        self.assertIn("daylight.py", paths)
        self.assertIn("settings.json", paths)
        for name, value in paths.items():
            self.assertEqual(value, hashlib.sha256((HERE / "heritage" / name).read_bytes()).hexdigest())
        self.assertEqual(api["PARK_HASH"], hashlib.sha256((STUDY / "Park.blend").read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main(verbosity=2)
