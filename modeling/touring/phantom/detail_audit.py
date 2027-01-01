"""Collect evaluated cabin geometry, including piping, text and Bezier grips."""

from pathlib import Path
import hashlib
import json
import runpy
import sys

import bpy
import numpy as np

PREFIXES = (
    "Ignition plate",
    "Bookmatched fascia",
    "Wheel | rim",
    "Spoke | ",
    "Salon / ",
    "Cockpit / ",
    "Cross-stitch",
    "Stalk legend",
    "Dial |",
    "Gauge hand",
    "Gauge scale",
    "Switch capping",
    "Door latch",
    "Seat adjustment",
    "Rear adjustment",
    "Tongue L",
    "Tongue R",
)


def value(original, deps):
    if original.hide_render or not original.visible_camera:
        return "hidden"
    active = original.evaluated_get(deps)
    mesh = active.to_mesh()
    try:
        if not mesh or not len(mesh.vertices) or not len(mesh.polygons):
            return "empty"
        h = hashlib.sha256()
        h.update(original.type.encode("ascii"))
        h.update(np.asarray(active.matrix_world, dtype="<f4").tobytes())
        for col, key, components, dtype in (
            (mesh.vertices, "co", 3, "<f4"),
            (mesh.loops, "vertex_index", 1, "<i4"),
            (mesh.polygons, "loop_total", 1, "<i4"),
            (mesh.polygons, "material_index", 1, "<i4"),
            (mesh.polygons, "use_smooth", 1, "?"),
        ):
            values = np.empty(len(col) * components, dtype)
            col.foreach_get(key, values)
            h.update(len(col).to_bytes(8, "little"))
            h.update(values.tobytes())
        return h.hexdigest()
    finally:
        active.to_mesh_clear()


def survey():
    sc = bpy.context.scene
    sc.frame_set(1)
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    # Hair CURVES use a different representation. Their individual pile
    # counts are in measure.py. CURVE (including the rim) must be tessellated.
    return {
        ob.name: value(ob, graph)
        for ob in sc.objects
        if ob.type in {"MESH", "CURVE", "FONT"} and ob.name.startswith(PREFIXES)
    }


if __name__ == "__main__":
    target = Path(sys.argv[sys.argv.index("--") + 1])
    obj = runpy.run_path(str(Path(__file__).with_name("measure.py")))["collect"]()
    detail = survey()
    with target.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
    with target.with_suffix(".evaluated.json").open("x", encoding="utf-8") as f:
        json.dump(detail, f, ensure_ascii=False, indent=2, allow_nan=False, sort_keys=True)
