"""Exercise the public build from factory defaults with no external scene."""

import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
CMD = ["blender", "-b", "--factory-startup", "--disable-autoexec", "--offline-mode", "-t", "4"]


def run_blender(*args):
    return subprocess.run(
        [*CMD, *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=180
    )


def create(name, dest):
    return run_blender("--python-exit-code", 1, "-P", HERE / "finish.py", "--", name, dest, 160, 2)


def tiny_image():
    import zlib
    from calibration.test_png import chunk, SIGNATURE

    ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    return SIGNATURE + ihdr + chunk(b"IDAT", zlib.compress(bytes(4))) + chunk(b"IEND", b"")


class Rebuild(unittest.TestCase):
    def test_closed_solid_and_portable_dimensions(self):
        for kind, d, h, foot, count in (
            ("vase", 106, 211, None, 3),
            ("bowl", 124, 75, 41, 1),
            ("gu", 127, 210, 71, 1),
        ):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as td:
                dest = Path(td) / "test scene"
                proc = create(kind, dest)
                self.assertEqual(proc.returncode, 0, proc.stdout[-670:])
                scene = dest / "model.blend"
                self.assertTrue(scene.is_file())
                proc = run_blender(scene, "--python-exit-code", 1, "-P", HERE / "check.py")
                self.assertEqual(proc.returncode, 0, proc.stdout[-670:])
                report = json.loads((dest / "report.json").read_bytes())
                for rep in ("measured_scene_bounds_mm", "glb"):
                    data = report[rep]
                    self.assertEqual([round(x, 2) for x in data["size_mm"]], [d, d, h])
                    if foot:
                        self.assertAlmostEqual(data["foot_mm"], foot, places=2)
                    self.assertEqual(data["mesh_count"], count)
                    self.assertEqual(data["body_open_or_inconsistent_edges"], 0)
                    self.assertTrue(data["packed_base_colour"])
                for file in ("hero.png", "detail.png"):
                    raw = (dest / file).read_bytes()
                    self.assertEqual(struct.unpack(">II", raw[16:24]), (160, 160))
                    self.assertNotIn(str(dest).encode(), raw)
                for file in ("model.blend", "model.glb", "section.json", "detail.png", "hero.png"):
                    self.assertEqual(
                        report["files"][file], hashlib.sha256((dest / file).read_bytes()).hexdigest()
                    )

    def test_shared_scene_has_relative_browser_and_framed_view(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "check"
            proc = create("vase", dest)
            self.assertEqual(proc.returncode, 0, proc.stdout[-670:])
            probe = """
import bpy
spaces = [p for s in bpy.data.screens for a in s.areas for p in a.spaces]
directories = [p.params.directory for p in spaces
               if p.type == 'FILE_BROWSER' and p.browse_mode == 'FILES' and p.params]
views = [p.region_3d for p in spaces if p.type == 'VIEW_3D' and p.region_3d]
print('BROWSER_SAFE', all(d in (b'//', b'') for d in directories))
print('VESSEL_FRAMED', any(.21 < v.view_distance < .6 and
                           abs(v.view_location.z - .1055) < .001 for v in views))
"""
            result = run_blender(dest / "model.blend", "--python-exit-code", 1, "--python-expr", probe)
            self.assertEqual(result.returncode, 0, result.stdout[-670:])
            self.assertIn("BROWSER_SAFE True", result.stdout)
            self.assertIn("VESSEL_FRAMED True", result.stdout)

    def test_bronze_color_is_not_interpreted_as_a_tangent_normal(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "patina"
            proc = create("gu", dest)
            self.assertEqual(proc.returncode, 0, proc.stdout[-670:])
            raw = (dest / "model.glb").read_bytes()
            (count,) = struct.unpack_from("<I", raw, 12)
            glb = json.loads(raw[20 : 20 + count])
            mat = glb["materials"][0]
            color = mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]
            self.assertTrue(glb["images"])
            if "normalTexture" in mat:
                normal = mat["normalTexture"]["index"]
                self.assertNotEqual(glb["textures"][color]["source"], glb["textures"][normal]["source"])

    def test_bronze_has_four_distinct_narrow_flange_runs(self):
        # The two opposite views show one front flange and the two side edges.
        # A 45-degree repeat adds prominent fins across both visible panels.
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "bronze"
            result = create("gu", dest)
            self.assertEqual(result.returncode, 0, result.stdout[-670:])
            probe = """
import bpy, math
m, = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name != 'Studio']
zs = [v.co.z for v in m.data.vertices]
z = min(zs, key=lambda x: abs(x - .08))
ring = sorted((math.atan2(v.co.x,-v.co.y), v.co.xy.length*1000)
              for v in m.data.vertices if abs(v.co.z-z)<1e-7 and v.co.xy.length>.018)
flags = [r > 23 for a,r in ring]
print('FLANGES', sum(v and not flags[i-1] for i,v in enumerate(flags)))
print('CLEAR_PANELS', all(r<22.8 for a,r in ring if abs(math.cos(a*2))<.2))
"""
            measured = run_blender(dest / "model.blend", "--python-exit-code", 1, "--python-expr", probe)
            self.assertEqual(measured.returncode, 0, measured.stdout[-670:])
            self.assertIn("FLANGES 4", measured.stdout)
            self.assertIn("CLEAR_PANELS True", measured.stdout)

    def test_corrupt_or_wrong_size_render_cannot_get_a_report(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "renders"
            result = create("bowl", dest)
            self.assertEqual(result.returncode, 0, result.stdout[-640:])
            for name, data in (("detail.png", b"not a PNG"), ("hero.png", tiny_image())):
                with self.subTest(name=name):
                    path = dest / name
                    old = path.read_bytes()
                    path.write_bytes(data)
                    result = run_blender(
                        dest / "model.blend", "--python-exit-code", 1, "-P", HERE / "check.py"
                    )
                    try:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse((dest / "report.json").exists())
                    finally:
                        path.write_bytes(old)
                        (dest / "report.json").unlink(missing_ok=True)

    def test_preserve_previous_work(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td)
            model = dest / "model.blend"
            model.write_bytes(b"existing work")
            self.assertNotEqual(create("vase", dest).returncode, 0)
            self.assertEqual(list(dest.iterdir()), [model])
            self.assertEqual(model.read_bytes(), b"existing work")

    def test_reject_unknown_study_before_creating_any_output(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "invalid"
            self.assertNotEqual(create("other", dest).returncode, 0)
            self.assertFalse(dest.exists())
