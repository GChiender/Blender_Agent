"""Measure the reopened native objects and reimport their glTF counterparts."""

import bpy, bmesh, json, hashlib, sys
import numpy as np
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from png_clean import clean_bytes

assert bpy.app.background
d = Path(bpy.data.filepath).parent
spec = json.loads((d / "section.json").read_text(encoding="utf8"))
cfg = spec["object"]
assert (d / "model.blend").resolve() == Path(bpy.data.filepath).resolve()


def measure():
    dg = bpy.context.evaluated_depsgraph_get()
    meshes = [
        o.evaluated_get(dg)
        for o in bpy.context.scene.objects
        if o.type in {"MESH", "CURVE"} and o.name != "Studio"
    ]
    pts = []
    for ob in meshes:
        m = ob.to_mesh()
        matrix = ob.matrix_world
        pts.extend((matrix @ p.co) * 1000 for p in m.vertices)
        ob.to_mesh_clear()
    lo = [min(p[k] for p in pts) for k in range(3)]
    hi = [max(p[k] for p in pts) for k in range(3)]
    size = [b - a for a, b in zip(lo, hi)]
    assert [round(x, 2) for x in size] == [cfg["diameter_mm"]] * 2 + [cfg["height_mm"]], size
    assert len(meshes) == (3 if spec["id"] == "vase" else 1), [o.name for o in meshes]
    body = max(meshes, key=lambda o: len(o.data.vertices) if o.type == "MESH" else 0)
    points = [body.matrix_world @ p.co * 1000 for p in body.data.vertices if abs(p.co.z) < 0.0000001]
    foot = 2 * max(p.xy.length for p in points)
    if cfg["foot_mm"]:
        assert round(foot, 2) == cfg["foot_mm"], foot
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-8)
    bad = sum(not (e.is_manifold and e.is_contiguous) for e in bm.edges)
    vol = bm.calc_volume(signed=True) * 1e9
    assert bad == 0 and vol > 0, (bad, vol)
    bm.free()
    assert any(
        n.type == "TEX_IMAGE" and n.image and n.image.packed_file
        for m in body.data.materials
        if m and m.node_tree
        for n in m.node_tree.nodes
    )
    return dict(
        size_mm=size,
        foot_mm=foot,
        mesh_count=len(meshes),
        body_volume_mm3=vol,
        body_open_or_inconsistent_edges=bad,
        packed_base_colour=True,
    )


def check_renders():
    settings = bpy.context.scene.render
    size = [
        v * settings.resolution_percentage // 100 for v in (settings.resolution_x, settings.resolution_y)
    ]
    for name in ("hero.png", "detail.png"):
        path = d / name
        clean_bytes(path.read_bytes(), keep_profile=True)
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            if list(image.size) != size:
                raise ValueError(f"{name} should match the scene resolution {size}")
            pixels = np.empty(len(image.pixels), dtype=np.float32)
            image.pixels.foreach_get(pixels)
            if (
                not np.isfinite(pixels).all()
                or np.ptp(pixels.reshape(-1, 4)[:, :3], axis=0).max() <= 0.01
            ):
                raise ValueError(f"Empty or invalid render: {name}")
        finally:
            bpy.data.images.remove(image)


check_renders()
native = measure()
assert not bpy.utils.blend_paths(absolute=True, packed=False), bpy.utils.blend_paths(
    absolute=True, packed=False
)
bpy.ops.wm.read_factory_settings(use_empty=True)
if bpy.ops.import_scene.gltf(filepath=str(d / "model.glb")) != {"FINISHED"}:
    raise RuntimeError("GLB import did not finish")
portable = measure()
if abs(portable["body_volume_mm3"] / native["body_volume_mm3"] - 1) > 0.00005:
    raise ValueError("Body volume changed during glTF round trip")
paths = ["model.glb", "model.blend", "hero.png", "detail.png", "section.json"]
r = dict(
    id=spec["id"],
    blender=bpy.app.version_string,
    object=cfg,
    measured_scene_bounds_mm=native,
    glb=portable,
    estimate=spec["approximation"],
    files={n: hashlib.sha256((d / n).read_bytes()).hexdigest() for n in paths},
)
with (d / "report.json").open("x", encoding="utf8") as f:
    json.dump(r, f, indent=2, ensure_ascii=False)
print("MEASURED", d.name, native)
