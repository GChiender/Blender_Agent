"""World/assembly adjustments, in metres, applied before ray tracing."""

import bpy as b
import numpy as np
from math import sin, cos, radians
from mathutils import Matrix, Vector

V = Vector
s = b.context.scene
O = s.objects


def node(tree, label):
    return next(n for n in tree.nodes if n.label == label)


def xyz(az, el):
    a, h = radians(az), radians(el)
    return (cos(a) * cos(h), sin(a) * cos(h), sin(h))


def weather(n, index):
    # A soft overcast bank intercepts the dome radiance. No light path switches.
    p = n.nodes

    def add(t, name, x, y):
        a = p.new("ShaderNode" + t)
        a.label = name
        a.location = (x, y)
        return a

    uv = next(k for k in p if k.type == "TEX_COORD").outputs["Generated"]
    dst = next(k for k in p if k.type == "BACKGROUND").inputs[0]
    src = dst.links[0].from_socket
    x = -1295 + index * 670
    y = -1300 - index * 468
    aim = add("VectorMath", "Overcast aspect " + str(index), x, y)
    aim.operation = "DOT_PRODUCT"
    n.links.new(uv, aim.inputs[0])
    penumbra = add("MapRange", "Sky gradient " + str(index), x + 212, y)
    penumbra.interpolation_type = "SMOOTHSTEP"
    n.links.new(aim.outputs["Value"], penumbra.inputs[0])
    shade = add("MixRGB", "Light through cloud " + str(index), x + 410, y + 188)
    shade.blend_type = "MULTIPLY"
    n.links.new(penumbra.outputs[0], shade.inputs[0])
    n.links.new(src, shade.inputs[1])
    n.links.new(shade.outputs[0], dst)

    def put(az, h, outer, inner, r, g, blue):
        aim.inputs[1].default_value = xyz(az, h)
        penumbra.inputs[1].default_value = cos(radians(outer))
        penumbra.inputs[2].default_value = cos(radians(inner))
        shade.inputs[2].default_value = (r, g, blue, 1.0)

    return put


def atmosphere():
    sky = s.world.node_tree
    cloud = [weather(sky, j) for j in range(6)]
    # Both cars originally share the side glazing and the meshes. The
    # parked visitor keeps its initial tint on object-level material slots.
    for pane, count in (("Side glass FL", 4), ("Side glass RL", 8)):
        base = O[pane].active_material
        park_slots = [
            slot
            for obj in b.data.objects
            if obj.name.startswith("Park  •  ")
            for slot in obj.material_slots
            if slot.material == base
        ]
        if len(park_slots) != count:
            raise ValueError("Expected the original visitor's glass")
        original = base.copy()
        original.name = "Park  •  " + base.name
        for slot in park_slots:
            slot.link = "OBJECT"
            slot.material = original
    car = O["Car park   /   Closed visitor"]
    loc = car.location.copy()
    f = O["Outer park   /   Hawthorn leaves"]
    m = f.active_material.copy()
    m.name = "Outer park   /   shaded leaves"
    f.active_material = m
    leaf = next(n for n in m.node_tree.nodes if n.type == "VECT_MATH")
    leaf.operation = "MULTIPLY"
    g = O["Recess liner FL"].active_material
    basin = next(k for k in g.node_tree.nodes if k.type == "BSDF_PRINCIPLED")

    def config(p):
        for j, settings in enumerate(cloud):
            settings(*p.get("veil" + str(j), [65.0, 35.0, 20.0, 3.0, 1.0, 1.0, 1.0]))
        node(sky, "Tree exposure").inputs[1].default_value = p.get("trees", [2.35, 2.46, 2.89])
        leaf.inputs[1].default_value = p.get("leaves", [0.851] * 3)
        car.location = loc + V(p.get("park", [0.0, 0.0, 0.0]))
        for lab, key, clr in [
            ("Side glass FL", "front", [0.46, 0.529, 0.65]),
            ("Side glass RL", "rear", [0.123, 0.135, 0.142]),
            ("Windscreen", "wind", [0.69, 0.655, 0.669]),
        ]:
            n = O[lab].active_material.node_tree.nodes["Group"]
            n.inputs["Normal pass"].default_value = (*p.get(key, clr), 1.0)
        n = basin.inputs
        n["Base Color"].default_value = (*p.get("basin", [0.01, 0.011, 0.016]), 1.0)
        n["Roughness"].default_value = p.get("liner", 0.39)
        n["Metallic"].default_value = p.get("metal", 0.0)
        n["Coat Weight"].default_value = p.get("coat", 0.16)
        n["Coat Roughness"].default_value = p.get("finish", 0.21)
        b.context.view_layer.update()

    return config


def screen():
    scene = b.context.scene
    old = scene.objects["Field • bay R • assembly"]
    col = old.users_collection[0]
    owner = b.data.objects.new("Field • photographers’ return", None)
    col.objects.link(owner)
    at = old.matrix_world @ Vector((1.77, 0.0, 0.0))
    ratio = 2.32 / 3.54
    owner.empty_display_size = 0.06
    cloth = None
    for piece in old.children:
        obj = piece.copy()
        obj.name = piece.name.replace("R • assembly", "Field return")
        col.objects.link(obj)
        obj.parent = owner
        if "tarp" in obj.name:
            cloth = piece.active_material.copy()
            cloth.name = "Barrier | cotton canvas • silver grey"
            obj.material_slots[0].link = "OBJECT"
            obj.material_slots[0].material = cloth
    assert cloth
    trans = next(n for n in cloth.node_tree.nodes if n.type == "BSDF_TRANSLUCENT")
    stops = next(n for n in cloth.node_tree.nodes if n.type == "VALTORGB").color_ramp.elements
    prev = {}

    def place(p):
        color = p.get("cloth", [0.12, 0.13, 0.16])
        for e, factor in zip(stops, (0.77, 1.23)):
            e.color = (*(x * factor for x in color), 1.0)
        cloth.diffuse_color = (*color, 1.0)
        trans.inputs["Color"].default_value = (*(c * 1.24 for c in color), 1.0)
        ang = radians(p.get("angle", -98.0))
        if ang == prev.get("ang"):
            return
        prev["ang"] = ang
        owner.matrix_world = (
            Matrix.Translation(at)
            @ Matrix.Rotation(ang, 4, "Z")
            @ Matrix.Diagonal((ratio, 1.0, 1.0, 1.0))
            @ Matrix.Translation((1.77, 0.0, 0.0))
        )
        b.context.view_layer.update()

    return place


def flag(name):
    card = s.objects[name]
    nodes = card.active_material.node_tree.nodes
    emission = next(n for n in nodes if n.type == "EMISSION")
    multiply = next(n for n in nodes if n.type == "VECT_MATH" and n.operation == "MULTIPLY")

    def configure(values):
        emission.inputs["Strength"].default_value = values[0]
        if not multiply.inputs[1].is_linked:
            multiply.inputs[1].default_value = values[1:4]

    return configure


def panels():
    crown = flag("Glass roof   /   Daylight")
    mask = flag("House   /   Blue window")
    arm = flag("South lawn   /   Sky silk")
    gallery = flag("Gallery   /   Broad return")

    def update(p):
        gallery(p["gallery"])
        crown(p.get("crown", [1.5768, 0.941, 0.852, 0.994]))
        mask(p.get("mask", [1.485, 0.821, 0.787, 0.802]))
        arm(p.get("arm", [1.594, 0.867, 0.873, 1.123]))

    return update


def grad():
    # Vertical bounce of the house scrim. The top rolls off below the roof,
    # the lower third catches warmer light returning from the grass.
    n = s.objects["House   /   Blue window"].active_material.node_tree
    e = next(k for k in n.nodes if k.type == "EMISSION")
    feed = e.inputs[0].links[0].from_socket
    axis = next(
        k for k in n.nodes if k.type == "SEPXYZ" and k.inputs[0].links[0].from_node.type == "NEW_GEOMETRY"
    )
    unit = n.nodes.new("ShaderNodeMapRange")
    unit.label = "Pavilion / falloff in metres"
    unit.inputs[1].default_value = 0.0
    unit.inputs[2].default_value = 4.6
    ramp = n.nodes.new("ShaderNodeValToRGB")
    ramp.label = "Skylight / window / warm return"
    cr = ramp.color_ramp
    cr.interpolation = "EASE"
    mix = n.nodes.new("ShaderNodeVectorMath")
    mix.operation = "MULTIPLY"
    n.links.new(axis.outputs["Z"], unit.inputs[0])
    n.links.new(unit.outputs[0], ramp.inputs[0])
    n.links.new(ramp.outputs[0], mix.inputs[1])
    n.links.new(feed, mix.inputs[0])
    n.links.new(mix.outputs[0], e.inputs[0])
    unit.location = (feed.node.location.x - 200, feed.node.location.y - 750)
    ramp.location = (unit.location.x + 190, unit.location.y)
    mix.location = (feed.node.location.x + 363, feed.node.location.y)
    e.location.x = mix.location.x + 218
    e.outputs[0].links[0].to_node.location.x = e.location.x + 195

    def put(p):
        stops = p["pavilion"]
        while len(cr.elements) > 2:
            cr.elements.remove(cr.elements[1])
        cr.elements[0].position = stops[0][0] / 4.6
        cr.elements[1].position = stops[-1][0] / 4.6
        for h, *_ in stops[1:-1]:
            cr.elements.new(h / 4.6)
        for el, (_, r, g, blue) in zip(cr.elements, stops):
            el.color = (r, g, blue, 1.0)

    return put


def lawn():
    grass = [m for m in b.data.materials if m.name.startswith("Lawn   /   ")]
    assert len(grass) == 2
    zones = [next(n for n in m.node_tree.nodes if n.type == "MAP_RANGE") for m in grass]
    ground, stalks = [
        next(
            n
            for n in m.node_tree.nodes
            if n.type == "VECT_MATH" and n.operation == "MULTIPLY" and not n.inputs[1].is_linked
        )
        for m in sorted(grass, key=lambda x: x.name, reverse=True)
    ]
    fence = b.data.materials["Barrier | fern"].node_tree
    green = [e for n in fence.nodes if n.type == "VALTORGB" for e in n.color_ramp.elements]
    old = [np.array(e.color) for e in green]

    def update(p):
        start, stop, floor = p["meadow"]
        for n in zones:
            n.inputs[1].default_value = start
            n.inputs[2].default_value = stop
            n.inputs[4].default_value = floor
        ground.inputs[1].default_value = p["sod"]
        stalks.inputs[1].default_value = p["tips"]
        for e, rgb in zip(green, old):
            e.color = rgb * [*p["fence"], 1.0]

    return update


def fill():
    m = b.data.materials
    plated = [m["Pantheon  /  " + k] for k in ("Satin chromium return", "Polished stainless lip")]
    sides = [
        m["Intake   /   " + k]
        for k in (
            "Flocked plenum",
            "Satin return",
            "Graphite landing",
            "Side landing",
            "Side turn",
            "Graphite edge",
        )
    ]
    bs = [next(n for n in c.node_tree.nodes if n.type == "BSDF_PRINCIPLED") for c in sides]
    originally = [tuple(n.inputs["Base Color"].default_value) for n in bs]

    # The unobstructed centre, the two flanks and the upper turns catch
    # different amounts of light. Split their finishes at existing joints.
    def separate(seed, names, label):
        a = seed.copy()
        a.name = "Intake   /   " + label
        for obj in names:
            slot = next(s for s in b.context.scene.objects[obj].material_slots if s.material == seed)
            slot.link = "OBJECT"
            slot.material = a
        a0 = next(n for n in a.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        base = tuple(a0.inputs["Base Color"].default_value)

        def coat(ratio, gloss):
            color = (*(k * ratio for k in base[:3]), 1.0)
            a.diffuse_color = a0.inputs["Base Color"].default_value = color
            a0.inputs["Specular IOR Level"].default_value = gloss

        return coat

    lower = separate(sides[0], ["Lower intake"], "Lower plenum")
    middle = separate(sides[-1], ["Lower grille cells"], "Die edge")
    outboard = separate(sides[-1], ["Pressed grille lattice " + side for side in "LR"], "Flank edge")

    def update(p):
        lower(*p["centre"])
        middle(*p["midcut"])
        outboard(*p["sidecut"])
        for material, rough in zip(plated, p["polish"]):
            node = next(n for n in material.node_tree.nodes if n.type == "BSDF_METALLIC")
            source = node.inputs["Roughness"].links[0].from_node
            assert source.operation == "MULTIPLY_ADD"
            source.inputs[2].default_value = rough - 0.5 * source.inputs[1].default_value
            material.roughness = rough
        for material, n, rgb, amount in zip(sides, bs, originally, p["mesh"]):
            color = (*(val * amount for val in rgb[:3]), 1.0)
            material.diffuse_color = n.inputs["Base Color"].default_value = color

    return update


def canopy():
    n = b.context.scene.objects["Glass roof   /   Daylight"].active_material.node_tree
    j = n.nodes
    tex = next(k for k in j if k.type == "TEX_COORD")
    glow = next(k for k in j if k.type == "EMISSION")
    old = glow.inputs[0].links[0].from_socket
    cut = j.new("ShaderNodeSeparateXYZ")
    cut.label = "Canopy in local metres"
    base = j.new("ShaderNodeMapRange")
    base.label = "Canopy / open edge to diffuse top"
    base.interpolation_type = "SMOOTHSTEP"
    mix = j.new("ShaderNodeVectorMath")
    mix.operation = "SCALE"
    n.links.new(tex.outputs["Object"], cut.inputs[0])
    n.links.new(cut.outputs["Z"], base.inputs[0])
    n.links.new(old, mix.inputs[0])
    n.links.new(base.outputs[0], mix.inputs["Scale"])
    n.links.new(mix.outputs[0], glow.inputs[0])
    cut.location = (tex.location.x + 232, tex.location.y - 438)
    base.location = (cut.location.x + 193, cut.location.y)
    mix.location = (glow.location.x + 20, glow.location.y)
    glow.location.x = mix.location.x + 208
    glow.outputs[0].links[0].to_node.location.x = glow.location.x + 203

    def update(p):
        for socket, value in zip(base.inputs[1:5], p["canopy"]):
            socket.default_value = value

    return update


def install(p):
    # Keep all world adjustments on the daylight stage. The car's
    # material finishes travel with it to the independent studio set.
    atmosphere()(p)
    screen()(p)
    panels()(p)
    canopy()(p)
    grad()(p)
    lawn()(p)
    fill()(p)
    b.context.view_layer.update()
