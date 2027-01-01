"""Read the active light paths in an assembled car, including the material network.

Comparisons allow for Blender's float storage only. These tolerances never
enter the image comparisons. Use in Blender background mode.
"""

from pathlib import Path
import hashlib
import json
import math
import runpy
import sys

import bpy

HERE = Path(__file__).resolve().parent
LIGHTS = {
    "Cloudbreak | West": ([1.0, 0.906, 0.904], 154.02),
    "Cloudbreak | North": ([0.84, 0.912, 1.0], 74.26),
    "Cloudbreak | South": ([0.918, 0.885, 1.0], 325.38),
    "High west   /   diffuse sunlight": ([1.0, 0.94, 0.882], 0.43),
}
CARDS = {
    "roof": "Above the hedge   /   Sky",
    "wing": "Gallery   /   Broad return",
    "wall": "House   /   Blue window",
    "sky": "South lawn   /   Sky silk",
    "port": "Glass roof   /   Daylight",
}


def one(items):
    items = list(items)
    if len(items) != 1:
        raise ValueError("Missing or ambiguous control")
    return items[0]


def upstream(tree, output="OUTPUT_MATERIAL"):
    root = one(n for n in tree.nodes if n.type == output and n.is_active_output)
    seen, queue = set(), [root]
    while queue:
        node = queue.pop()
        if node in seen:
            continue
        if node.mute or node.type in {"LIGHT_PATH", "SCRIPT"}:
            raise ValueError("Unexpected shader switch")
        seen.add(node)
        for socket in node.inputs:
            queue.extend(
                edge.from_node for edge in socket.links if not edge.is_muted and edge.is_valid
            )
    return seen


def audit(settings):
    scene = bpy.context.scene
    runpy.run_path(str(HERE / "build.py"))["verify"](scene)
    readings = {}

    def record(name, actual, expected):
        if name in readings:
            raise ValueError("Duplicate control")
        actual, expected = list(actual), list(expected)
        if len(actual) != len(expected) or not all(
            math.isclose(a, b, abs_tol=2.0e-6, rel_tol=2.0e-6) for a, b in zip(actual, expected)
        ):
            raise ValueError(f"Unexpected value in {name}")
        readings[name] = actual

    def labelled(nodes, title):
        return one(n for n in nodes if n.label == title)

    for name, power in zip(LIGHTS, settings.get("lamps", [[1.0, 1.0, 1.0]] * 4), strict=True):
        ob = scene.objects[name]
        rgb, energy = LIGHTS[name]
        if ob.hide_render or ob.data.use_nodes:
            raise ValueError("Check the outdoor light rig")
        record(
            name,
            [x * ob.data.energy for x in ob.data.color],
            [x * y * energy for x, y in zip(rgb, power)],
        )

    for key, name in CARDS.items():
        ob = scene.objects[name]
        nodes = upstream(ob.active_material.node_tree)
        emit = one(n for n in nodes if n.type == "EMISSION")
        if ob.hide_render or not emit.inputs[0].is_linked or emit.inputs[1].is_linked:
            raise ValueError("Disconnected or invisible reflector " + name)
        values = [emit.inputs[1].default_value]
        if key != "wall":
            mul = one(
                n
                for n in nodes
                if n.type == "VECT_MATH" and n.operation == "MULTIPLY" and not n.inputs[1].is_linked
            )
            values.extend(mul.inputs[1].default_value)
        record(name, values, settings[key])
        if key == "wall":
            gradient = labelled(nodes, "Skylight / window / warm return").color_ramp
            for i, (el, goal) in enumerate(
                zip(gradient.elements, settings["wall_return"], strict=True)
            ):
                record("pavilion." + str(i), [el.position * 4.6, *el.color[:3]], goal)
        if key == "sky":
            a, b, c, d = settings["silk"]
            cut = labelled(nodes, "Field fill vertical roll")
            tint = labelled(nodes, "Field fill horizon / sky")
            record(
                "rim lighting",
                [
                    cut.inputs[1].default_value,
                    cut.inputs[2].default_value,
                    *tint.inputs[1].default_value[:3],
                    *tint.inputs[2].default_value[:3],
                ],
                [a, b, *c, *d],
            )
        if key == "wing" and "gradient" in settings:
            for i, edge in enumerate(("Ground return", "Skylight")):
                mix = labelled(nodes, edge)
                for j in (0, 1):
                    record(
                        f"tint.{i}.{j}",
                        mix.inputs[j + 1].default_value[:3],
                        settings["gradient"][2 * i + j],
                    )

    world = upstream(scene.world.node_tree, "OUTPUT_WORLD")
    for i, row in enumerate(settings["sky_tint"]):
        label = f"Light through cloud {i}"
        record(label, labelled(world, label).inputs[2].default_value[:3], row)
    horizon = labelled(world, "Sky reaching shade and crown")
    record("lower", horizon.inputs[1].default_value[:3], settings["shade"])
    record("upper", horizon.inputs[2].default_value[:3], settings["tree"])
    for m in ("Satin chromium return", "Polished stainless lip", "Inner flutes"):
        material = bpy.data.materials["Pantheon  /  " + m]
        nodes = upstream(material.node_tree)
        metallic = one(n for n in nodes if n.type == "BSDF_METALLIC")
        grain = labelled(nodes, "Roughness ± variation")
        if metallic.fresnel_type != "PHYSICAL_CONDUCTOR" or not metallic.inputs["Roughness"].is_linked:
            raise ValueError("Check conductor definition")
        mean = grain.inputs[1].default_value * 0.5 + grain.inputs[2].default_value
        goal = dict(
            zip(
                ("Satin chromium return", "Polished stainless lip", "Inner flutes"),
                [*settings["polish"], settings["groove"][0]],
            )
        )
        record(m, [mean], [goal[m]])
    for index in range(1, 23):
        vane = scene.objects[f"Pantheon vane {index:02d}"]
        if [slot.name for slot in vane.material_slots] != [
            "Pantheon  /  " + k
            for k in ("Satin chromium return", "Inner flutes", "Polished stainless lip")
        ]:
            raise ValueError("One or more grille materials were replaced")
    for key, name in (("bounce", "West"), ("bridge", "East")):
        label = name + "   /   low muslin"
        if key not in settings:
            if label in scene.objects:
                raise ValueError("Unspecified lighting accessory")
            continue
        angle, r, w, lo, hi, dye, tilt = settings[key]
        ob = scene.objects[label]
        if ob.hide_render or ob.type != "MESH":
            raise ValueError("Unlit bounce")
        bs = one(n for n in upstream(ob.active_material.node_tree) if n.type == "BSDF_PRINCIPLED")
        record(
            label,
            [*ob.location, *ob.scale, *ob.rotation_euler, *bs.inputs["Base Color"].default_value[:3]],
            [
                -2.848 + r * math.cos(math.radians(angle)),
                r * math.sin(math.radians(angle)),
                (lo + hi) * 0.5,
                w,
                1.0,
                hi - lo,
                math.radians(tilt),
                0.0,
                math.radians(angle) + math.pi / 2,
                *dye,
            ],
        )
    return {
        "readings": readings,
        "neighbour": runpy.run_path(str(HERE / "park.py"))["inspect_neighbour"](scene),
        "vanes": 22,
        "light_rig": len(CARDS) + sum(k in settings for k in ("bounce", "bridge")),
    }


if __name__ == "__main__":
    recipe = HERE / "settings.json"
    report = audit(json.loads(recipe.read_text(encoding="utf-8")))
    report["model_sha256"] = runpy.run_path(str(HERE / "build.py"))["sha"](Path(bpy.data.filepath))
    report["settings_sha256"] = hashlib.sha256(recipe.read_bytes()).hexdigest()
    payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if args:
        with Path(args[0]).open("x", encoding="utf-8") as stream:
            stream.write(payload)
    print("VERIFIED", report["model_sha256"], len(report["readings"]))
