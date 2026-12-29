"""Check the actual downloadable files. Needs zstd for compressed Blender scenes."""

import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent


def read_records():
    assignment = (ROOT / "collection.js").read_text(encoding="utf8").strip()
    return json.loads(assignment.removeprefix("window.COLLECTION = ").removesuffix(";"))


def scene_data(path):
    with path.open("rb") as f:
        if f.read(7) == b"BLENDER":
            return path.read_bytes()
    return subprocess.check_output(["zstd", "-qd", "-c", "--", str(path)], timeout=30)


class Gallery(unittest.TestCase):
    def test_local_downloads_and_photographs(self):
        records = read_records()
        ids = [v["id"] for v in records]
        self.assertTrue({"cup", "vase", "gu", "red", "celadon", "bowl"} <= set(ids))
        self.assertEqual(len(set(ids)), len(ids))
        for item in records:
            with self.subTest(study=item["id"]):
                names = [item[k] for k in ("blend", "glb", "render", "embed")]
                if item["id"] != "celadon":
                    names.append(item["reference"])
                    self.assertTrue(
                        item["source"].startswith("https://www.metmuseum.org/art/collection/search/")
                    )
                names.extend(v["src"] for v in item.get("views", []))
                for name in names:
                    file = ROOT / name
                    self.assertEqual(file.resolve().parent, ROOT / "assets" / item["id"])
                    self.assertTrue(file.is_file(), name)
                    self.assertGreater(file.stat().st_size, 32, name)

    def test_embedded_web_copy_matches_standalone_glb(self):
        for item in read_records():
            with self.subTest(study=item["id"]):
                blob = (ROOT / item["glb"]).read_bytes()
                self.assertEqual(blob[:12], struct.pack("<4sII", b"glTF", 2, len(blob)))
                size, kind = struct.unpack_from("<I4s", blob, 12)
                self.assertEqual(kind, b"JSON")
                data = json.loads(blob[20 : 20 + size])
                self.assertTrue(data["meshes"])
                self.assertFalse(
                    any("uri" in node for key in ("images", "buffers") for node in data.get(key, []))
                )
                self.assertFalse(data.get("cameras"))
                for mat in data["materials"]:
                    tex = mat.get("pbrMetallicRoughness", {}).get("baseColorTexture")
                    if tex and "normalTexture" in mat:
                        indices = (tex["index"], mat["normalTexture"]["index"])
                        self.assertEqual(len({data["textures"][i]["source"] for i in indices}), 2)
                code = (ROOT / item["embed"]).read_text(encoding="ascii").strip()
                start = f"""window.GALLERY_GLB("{item["id"]}", '"""
                self.assertTrue(code.startswith(start) and code.endswith("');"))
                inside = base64.b64decode(code[len(start) : -3], validate=True)
                self.assertEqual(hashlib.sha256(inside).digest(), hashlib.sha256(blob).digest())

    def test_downloads_omit_workstation_paths(self):
        private = re.compile(
            rb"/(?:home|Users|tmp)/[a-zA-Z0-9_.-]+|[A-Za-z]:[\\/](?:Users|Workspace)[\\/]|\btask_[0-9]{8}",
            re.I,
        )
        for item in read_records():
            with self.subTest(study=item["id"]):
                raw = scene_data(ROOT / item["blend"])
                self.assertTrue(raw.startswith(b"BLENDER"))
                self.assertIsNone(private.search(raw), item["blend"])
                self.assertIsNone(private.search((ROOT / item["glb"]).read_bytes()), item["glb"])

    def test_released_model_identities(self):
        for item in read_records():
            for key in ("glb", "blend"):
                with self.subTest(study=item["id"], kind=key):
                    source = ROOT / item[key]
                    digest = hashlib.sha256(source.read_bytes()).hexdigest()
                    self.assertEqual(item.get("sha256", {}).get(key), digest)

    def test_reports_match_released_artifacts(self):
        for item in read_records():
            with self.subTest(study=item["id"]):
                folder = (ROOT / item["glb"]).parent
                name = "report.json" if item["blend"].endswith("model.blend") else "reopen.json"
                data = json.loads((folder / name).read_bytes())
                if name == "report.json":
                    self.assertEqual(data["object"]["url"], item["source"])
                    for file in ("hero.png", "detail.png", "section.json", "model.glb", "model.blend"):
                        self.assertEqual(
                            data["files"][file], hashlib.sha256((folder / file).read_bytes()).hexdigest()
                        )
                else:
                    self.assertTrue(data["active_screw"])
                native = data.get("editable") or data["measured_scene_bounds_mm"]
                for a, b in zip(native["size_mm"], data["glb"]["size_mm"], strict=True):
                    self.assertAlmostEqual(a, b, places=3)
                if item["id"] in ("red", "cup"):
                    trace = json.loads((folder / "section.json").read_bytes())
                    self.assertEqual(
                        trace["photo"]["sha256"],
                        hashlib.sha256((ROOT / item["reference"]).read_bytes()).hexdigest(),
                    )
