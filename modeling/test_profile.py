"""Public numerical interface and the real Blender subprocess."""

import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
CUP = [[0, 0], [20, 0], [20, 40], [18, 40], [18, 3], [0, 3]]
TUBE = [[10, -5], [20, -5], [20, 5], [10, 5]]


class Design(unittest.TestCase):
    def test_hollow_base_keeps_cavity_when_order_reverses(self):
        self.assertTrue((HERE / "build.py").is_file(), "Missing JARVIS profile CLI")
        from .build import design

        spec = design({"profile_mm": CUP[::-1]})
        self.assertEqual(spec["profile_mm"], CUP)
        self.assertEqual(spec["size_mm"], [40, 40, 40])
        self.assertEqual(spec["genus"], 0)
        self.assertAlmostEqual(spec["volume_mm3"], 4012 * math.pi)
        self.assertLess(spec["mesh_mm3"], spec["volume_mm3"])

    def test_tube_does_not_fill_axis_or_reuse_stale_summary(self):
        from .build import design

        d = design({"profile_mm": TUBE[2:] + TUBE[:2], "segments": 64, "volume_mm3": 1, "genus": 0})
        self.assertEqual(d["profile_mm"], TUBE)
        self.assertEqual(d["genus"], 1)
        self.assertAlmostEqual(d["volume_mm3"], 3000 * math.pi)
        self.assertAlmostEqual(d["mesh_mm3"], 9409.645471638)
        self.assertEqual(design(d), d)

    def test_declared_size_respects_decimal_roundoff_and_excludes_booleans(self):
        from .build import design

        invalid = {"profile_mm": [[0, 0], [0.5, 0], [0.5, 1], [0, 1]], "size_mm": [True, True, True]}
        with self.subTest(case="booleans"), self.assertRaises(ValueError):
            design(invalid)
        decimal = {"profile_mm": [[0, 0.1], [10, 0.1], [10, 0.3], [0, 0.3]], "size_mm": [20, 20, 0.2]}
        with self.subTest(case="roundoff"):
            try:
                self.assertAlmostEqual(design(decimal)["size_mm"][2], 0.2)
            except ValueError as exc:
                self.fail(f"Valid decimal height rejected: {exc}")

    def test_invalid_input_never_becomes_a_solid(self):
        from .build import design

        bad = [
            {"profile_mm": [[0, 0], [8, 5], [6, 1], [0, 6]]},  # self-crossing
            {"profile_mm": [[0, 0], [8, 0], [8, 5], [0, 5], [4, 0]]},  # touch
            {"profile_mm": [[0, 0], [8, 0], [8, 5], [0, 5], [0, 0]]},
            {"profile_mm": [[-1, 0], [5, 0], [5, 4], [-1, 4]]},
            {"profile_mm": [[0, 0], [8, 0], [8, 5]]},  # pinched bottom
            {"profile_mm": [[0, 0], [True, 0], [8, 5], [0, 5]]},
            {"profile_mm": [[0, 0], [8, 0], [8, math.inf], [0, 5]]},
            {"profile_mm": []},
            {"profile_mm": None},
            {"profile_mm": CUP, "segments": 31},
            {"profile_mm": CUP, "size_mm": [4, 4, 4]},
            {"profile_mm": CUP, "stock": "plate"},
            {"profile_mm": CUP, "glaze": "not a color"},
        ]
        for request in bad:
            with self.subTest(request=request):
                with self.assertRaises(ValueError):
                    design(request)

    def test_minimum_edge_allows_decimal_boundary(self):
        from .build import design

        specimen = [[0, 5], [10, 5], [10, 5.01], [0, 5.01]]
        try:
            self.assertAlmostEqual(design({"profile_mm": specimen})["size_mm"][2], 0.01)
        except ValueError as exc:
            self.fail(f"Boundary edge falsely rejected: {exc}")
        with self.assertRaises(ValueError):
            design({"profile_mm": [[0, 5], [10, 5], [10, 5.009], [0, 5.009]]})


class Blender(unittest.TestCase):
    def test_open_section_and_inner_wall_uv_seams(self):
        # glTF flips V. A tall solid cylinder's long outer wall is one run,
        # whereas a tube's inner wall must close at the first section point.
        solid = [[0, 0], [20, 0], [20, 100], [0, 100]]
        cases = [
            (solid, 0, [0.015625, 0.15401786, 0.84598214, 0.984375]),
            (TUBE, 1, [0.015625, 0.2578125, 0.5, 0.7421875, 0.984375]),
        ]
        for points, genus, expected_v in cases:
            with self.subTest(genus=genus), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                source, output = base / "source.json", base / "uv"
                source.write_text(json.dumps({"profile_mm": points, "segments": 64}))
                result = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(HERE / "build.py"),
                        str(source),
                        str(output),
                        "--resolution",
                        "192",
                        "--samples",
                        "2",
                        "--bake-size",
                        "256",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=150,
                )
                self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1500:])
                self.assertEqual(
                    json.loads((output / "reopen.json").read_bytes())["glb"]["genus"], genus
                )
                raw = (output / "profile.glb").read_bytes()
                end = 20 + struct.unpack_from("<I", raw, 12)[0]
                doc = json.loads(raw[20:end])
                attributes = doc["meshes"][0]["primitives"][0]["attributes"]
                acc = doc["accessors"][attributes["TEXCOORD_0"]]
                self.assertEqual((acc["componentType"], acc["type"]), (5126, "VEC2"))
                view = doc["bufferViews"][acc["bufferView"]]
                start = end + 8 + view.get("byteOffset", 0) + acc.get("byteOffset", 0)
                stride = view.get("byteStride", 8)
                pairs = [struct.unpack_from("<2f", raw, start + i * stride) for i in range(acc["count"])]
                for axis in zip(*pairs):
                    self.assertGreaterEqual(min(axis), 0)
                    self.assertLessEqual(max(axis), 1)
                actual_v = sorted(set(round(v, 6) for u, v in pairs))
                self.assertEqual(actual_v, [round(v, 6) for v in expected_v])

    def test_baked_cup_contains_a_standalone_base_color_texture(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "cup.json"
            source.write_text(json.dumps({"profile_mm": CUP, "segments": 64}))
            output = base / "baked"
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(HERE / "build.py"),
                    str(source),
                    str(output),
                    "--resolution",
                    "192",
                    "--samples",
                    "2",
                    "--bake-size",
                    "256",
                ],
                capture_output=True,
                text=True,
                timeout=150,
            )
            self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1500:])
            raw = (output / "profile.glb").read_bytes()
            end = 20 + struct.unpack_from("<I", raw, 12)[0]
            gltf = json.loads(raw[20:end])
            primitive = gltf["meshes"][0]["primitives"][0]
            self.assertIn("TEXCOORD_0", primitive["attributes"])
            mat = gltf["materials"][primitive["material"]]["pbrMetallicRoughness"]
            texture = gltf["textures"][mat["baseColorTexture"]["index"]]
            image = gltf["images"][texture["source"]]
            self.assertNotIn("uri", image)
            view = gltf["bufferViews"][image["bufferView"]]
            offset = end + 8 + view.get("byteOffset", 0)
            self.assertEqual(raw[offset : offset + 8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack_from(">II", raw, offset + 16), (256, 256))
            report = json.loads((output / "reopen.json").read_bytes())
            self.assertEqual(report["glb"]["genus"], 0)
            self.assertTrue(report["glb"]["watertight"])

    def test_delivers_reopened_editable_model_and_matching_web_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            output = base / "展品 one"
            source = base / "request.json"
            source.write_text(json.dumps({"profile_mm": TUBE, "segments": 64}))
            cmd = [
                sys.executable,
                "-B",
                str(HERE / "build.py"),
                str(source),
                str(output),
                "--resolution",
                "192",
                "--samples",
                "2",
            ]
            build = subprocess.run(cmd, capture_output=True, text=True, timeout=150)
            self.assertEqual(build.returncode, 0, (build.stdout + build.stderr)[-1200:])
            self.assertTrue((output / "reopen.json").is_file(), "Success requires a reopen report")
            data = json.loads((output / "reopen.json").read_text(encoding="utf8"))
            self.assertTrue(data["active_screw"])
            self.assertGreater(data["edit_delta_mm"], 0)
            for stage in ("editable", "glb"):
                metrics = data[stage]
                self.assertTrue(metrics["watertight"])
                self.assertEqual(metrics["genus"], 1)
                self.assertEqual(metrics["components"], 1)
                self.assertEqual(metrics["meridians_checked"], 4)
                self.assertAlmostEqual(metrics["volume_mm3"], 9409.64547, delta=0.5)
                for dim, ref in zip(metrics["size_mm"], [40, 40, 10], strict=True):
                    self.assertAlmostEqual(dim, ref, delta=0.001)
            self.assertEqual((output / "profile.glb").read_bytes()[:4], b"glTF")
            png = (output / "profile.png").read_bytes()
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            self.assertFalse(b"tEXtFile" in png, "Blender embedded a private work path")
            self.assertEqual(png[24:26], b"\x08\x02", "Expected a clean 8-bit RGB image")
            native = (output / "profile.blend").read_bytes()
            self.assertEqual(native[:7], b"BLENDER")
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(native, (output / "profile.blend").read_bytes())
