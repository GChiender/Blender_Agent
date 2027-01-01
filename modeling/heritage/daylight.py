"""Adjust real daylight reflectors, the meadow and specified bright metal finishes.

Every source acts across every camera. Parameters describe lamps, fabric or
surface appearance, never a photo location, pixel mask or a camera-ray filter.
"""

import bpy


def scale(color, factors):
    return tuple(a * b for a, b in zip(color, factors))


def tagged(nodes, name):
    (n,) = [n for n in nodes if n.label == name]
    return n


def by_type(nodes, kind):
    (n,) = [n for n in nodes if n.type == kind]
    return n


def perspective(tree):
    """The light bounced from the grass differs from the overcast top edge."""
    nodes = tree.nodes
    emit = by_type(nodes, "EMISSION")
    feed = emit.inputs[0].links[0].from_socket
    projection = by_type(nodes, "TEX_COORD")
    split = nodes.new("ShaderNodeSeparateXYZ")
    split.label = "Silk frame"
    split.location = (-835, -873)
    grad = nodes.new("ShaderNodeMapRange")
    grad.label = "Field fill vertical roll"
    grad.interpolation_type = "SMOOTHSTEP"
    grad.location = (-605, -873)
    pigment = nodes.new("ShaderNodeMixRGB")
    pigment.label = "Field fill horizon / sky"
    pigment.location = (-354, -713)
    modulate = nodes.new("ShaderNodeVectorMath")
    modulate.label = "Diffuse return"
    modulate.operation = "MULTIPLY"
    modulate.location = (291, -120)
    emit.location.x += 242
    emit.outputs[0].links[0].to_node.location.x += 242
    connect = tree.links.new
    connect(projection.outputs["Object"], split.inputs[0])
    connect(split.outputs["Z"], grad.inputs[0])
    connect(grad.outputs[0], pigment.inputs[0])
    connect(pigment.outputs[0], modulate.inputs[1])
    connect(feed, modulate.inputs[0])
    connect(modulate.outputs[0], emit.inputs[0])

    def apply(values):
        lo, hi, lower, upper = values
        if not -0.6 < lo < hi < 0.6:
            raise ValueError("Invalid silk height")
        grad.inputs[1].default_value = lo
        grad.inputs[2].default_value = hi
        pigment.inputs[1].default_value = (*lower, 1.0)
        pigment.inputs[2].default_value = (*upper, 1.0)

    return apply


def gradient(tree):
    """Light across the two ends of a wide muslin, interpolated in the frame of the cloth."""
    nodes = tree.nodes
    emit = by_type(nodes, "EMISSION")
    feed = emit.inputs[0].links[0].from_socket
    coords = by_type(nodes, "TEX_COORD")
    xy = nodes.new("ShaderNodeSeparateXYZ")
    xy.label = "Reflector local frame"
    xy.location = (-869, -911)
    connect = tree.links.new
    connect(coords.outputs["Object"], xy.inputs[0])
    axes = []
    for index, label in enumerate(("X", "Z")):
        unit = nodes.new("ShaderNodeMapRange")
        unit.label = "Muslin " + label
        unit.location = (-643, -706 - index * 295)
        unit.inputs[1].default_value = -0.5
        unit.inputs[2].default_value = 0.5
        connect(xy.outputs[label], unit.inputs[0])
        axes.append(unit)
    edge = []
    for index, label in enumerate(("Ground return", "Skylight")):
        tone = nodes.new("ShaderNodeMixRGB")
        tone.label = label
        tone.location = (-401, -579 - index * 286)
        connect(axes[0].outputs[0], tone.inputs[0])
        edge.append(tone)
    wash = nodes.new("ShaderNodeMixRGB")
    wash.label = "Two-axis illumination"
    wash.location = (-121, -723)
    connect(axes[1].outputs[0], wash.inputs[0])
    for sock, node in zip(wash.inputs[1:], edge, strict=True):
        connect(node.outputs[0], sock)
    multiply = nodes.new("ShaderNodeVectorMath")
    multiply.operation = "MULTIPLY"
    multiply.label = "Reflected irradiance"
    multiply.location = (246, -239)
    connect(feed, multiply.inputs[0])
    connect(wash.outputs[0], multiply.inputs[1])
    connect(multiply.outputs[0], emit.inputs[0])
    emit.location.x += 229
    emit.outputs[0].links[0].to_node.location.x += 229

    def set_tone(corners):
        if len(corners) != 4:
            raise ValueError("Four corners required")
        for i, (row, edge_index) in enumerate(((0, 1), (0, 2), (1, 1), (1, 2))):
            edge[row].inputs[edge_index].default_value = (*corners[i], 1.0)

    return set_tone


def reflection(scene):
    mats = bpy.data.materials
    nodes = scene.world.node_tree.nodes
    area = {
        k: scene.objects[name].active_material.node_tree
        for k, name in (
            ("roof", "Above the hedge   /   Sky"),
            ("wing", "Gallery   /   Broad return"),
            ("wall", "House   /   Blue window"),
            ("sky", "South lawn   /   Sky silk"),
            ("port", "Glass roof   /   Daylight"),
        )
    }
    mix_light = gradient(area["wing"])
    silk = perspective(area["sky"])
    sky = [tagged(nodes, "Light through cloud " + str(j)) for j in range(6)]
    tree = tagged(nodes, "Tree exposure")
    # The tree line is shaded below the crown. Use the environment direction,
    # not the screen position, so all views and all bounces agree.
    z = nodes.new("ShaderNodeSeparateXYZ")
    z.label = "Canopy elevation"
    z.location = (tree.location.x - 673, tree.location.y - 331)
    field = nodes.new("ShaderNodeMapRange")
    field.interpolation_type = "SMOOTHSTEP"
    field.label = "Open crown"
    field.location = (z.location.x + 206, z.location.y)
    fade = nodes.new("ShaderNodeMixRGB")
    fade.label = "Sky reaching shade and crown"
    fade.location = (z.location.x + 432, z.location.y)
    link = scene.world.node_tree.links.new
    link(by_type(nodes, "TEX_COORD").outputs["Generated"], z.inputs[0])
    link(z.outputs["Z"], field.inputs[0])
    link(field.outputs[0], fade.inputs[0])
    link(fade.outputs[0], tree.inputs[1])
    gain = {k: by_type(t.nodes, "EMISSION").inputs[1] for k, t in area.items()}
    light = {k: t.nodes["Vector Math"].inputs[1] for k, t in area.items() if k != "wall"}
    shade = tagged(area["wall"].nodes, "Skylight / window / warm return").color_ramp
    lawn = [m for m in mats if m.name.startswith("Lawn   /   ")]
    if len(lawn) != 2:
        raise ValueError("Unknown grass")
    dusk = [by_type(m.node_tree.nodes, "MAP_RANGE") for m in lawn]
    grass = []
    for material in lawn:
        (socket,) = [
            n.inputs[1]
            for n in material.node_tree.nodes
            if n.type == "VECT_MATH" and n.operation == "MULTIPLY" and not n.inputs[1].is_linked
        ]
        grass.append((socket, tuple(socket.default_value)))
    fence = by_type(mats["Barrier | fern"].node_tree.nodes, "VALTORGB").color_ramp
    pigment = [tuple(e.color) for e in fence.elements]

    leaves = scene.objects["Outer park   /   Hawthorn leaves"].active_material.node_tree
    foliage = next(n for n in leaves.nodes if n.type == "VECT_MATH").inputs[1]
    lights = [
        scene.objects[n].data
        for n in (
            "Cloudbreak | West",
            "Cloudbreak | North",
            "Cloudbreak | South",
            "High west   /   diffuse sunlight",
        )
    ]
    levels = [(tuple(light.color), light.energy) for light in lights]

    def configure(book):
        for lamp, (dye, watts), values in zip(lights, levels, book["lamps"], strict=True):
            color = scale(dye, values)
            peak = max(color)
            lamp.color = tuple(x / peak for x in color)
            lamp.energy = watts * peak
        foliage.default_value = book.get("foliage", [0.45, 0.38, 1.35])
        for index, n in enumerate(sky):
            n.inputs[2].default_value = (*book["sky_tint"][index], 1.0)
        field.inputs[1].default_value, field.inputs[2].default_value = book["clearing"]
        fade.inputs[1].default_value = (*book["shade"], 1.0)
        fade.inputs[2].default_value = (*book["tree"], 1.0)
        mix_light(book.get("gradient", [[1.0, 1.0, 1.0]] * 4))
        silk(book["silk"])
        for k, socket in gain.items():
            socket.default_value = book[k][0]
        for k, socket in light.items():
            socket.default_value = book[k][1:]
        for e, (h, r, g, blue) in zip(shade.elements, book["wall_return"], strict=True):
            if abs(e.position * 4.6 - h) > 1.0e-5:
                raise ValueError("Fabric stops displaced")
            e.color = (r, g, blue, 1.0)
        for node in dusk:
            node.inputs[1].default_value, node.inputs[2].default_value, node.inputs[4].default_value = (
                book["shade_band"]
            )
        for sock, orig in grass:
            sock.default_value = scale(orig, book["lawn"])
        for e, base in zip(fence.elements, pigment, strict=True):
            e.color = (*scale(base, book["canvas"]), 1.0)

    return configure


def polished():
    table = bpy.data.materials
    finishes = [table["Pantheon  /  " + s] for s in ("Satin chromium return", "Polished stainless lip")]
    lip = table["Intake   /   Die edge"]
    edge = by_type(lip.node_tree.nodes, "BSDF_PRINCIPLED")
    edge_color = tuple(edge.inputs["Base Color"].default_value)

    rib = by_type(finishes[0].node_tree.nodes, "BSDF_METALLIC")
    rubbed = tagged(finishes[0].node_tree.nodes, "Polishing grain")
    throats = {}
    for name in ("Lower plenum", "Flocked plenum", "Flank edge", "Graphite edge", "Side landing"):
        mat = table["Intake   /   " + name]
        shader = by_type(mat.node_tree.nodes, "BSDF_PRINCIPLED")
        throats[name] = (
            mat,
            shader,
            tuple(shader.inputs["Base Color"].default_value)[:3],
            shader.inputs["Specular IOR Level"].default_value,
        )

    # The upper and lower intakes have separate recesses but share a single
    # material slot. Use a continuous blend in physical height across the
    # solid divider, independent of either camera or focal length.
    mat, felt, original, _ = throats.pop("Flocked plenum")
    tree = mat.node_tree
    create = tree.nodes.new
    link = tree.links.new
    geometry = create("ShaderNodeNewGeometry")
    geometry.location = (-993, -411)
    height = create("ShaderNodeSeparateXYZ")
    height.location = (-790, -411)
    blend = create("ShaderNodeMapRange")
    blend.location = (-583, -445)
    blend.label = "Top and foot intakes"
    blend.interpolation_type = "SMOOTHSTEP"
    blend.inputs[1].default_value = 0.371
    blend.inputs[2].default_value = 0.478
    color = create("ShaderNodeMixRGB")
    color.location = (-259, 168)
    color.label = "Intake lining"
    link(geometry.outputs["Position"], height.inputs[0])
    link(height.outputs["Z"], blend.inputs[0])
    link(blend.outputs[0], color.inputs[0])
    link(color.outputs[0], felt.inputs["Base Color"])

    lining = table["46  |  Radiator blade • vertical grain"].copy()
    lining.name = "Pantheon  /  Inner flutes"
    for ix in range(1, 23):
        vane = bpy.context.scene.objects[f"Pantheon vane {ix:02d}"]
        slot = vane.material_slots[1]
        if slot.name != "46  |  Radiator blade • vertical grain":
            raise ValueError("Vane stack changed")
        slot.link = "OBJECT"
        slot.material = lining
    satin = tagged(lining.node_tree.nodes, "Roughness ± variation")
    core = by_type(lining.node_tree.nodes, "BSDF_METALLIC")

    def adjust(book):
        r, grain, align = book["groove"]
        core.inputs["Anisotropy"].default_value = grain
        core.inputs["Rotation"].default_value = align
        lining.roughness = r
        satin.inputs[1].default_value = 0.48 * r
        satin.inputs[2].default_value = 0.76 * r
        for i, factor in enumerate(book["felt"], 1):
            color.inputs[i].default_value = (*(x * factor for x in original), 1.0)
        strength, orient, finish = book.get("brushing", [0.0, 0.0, 1.0])
        rib.inputs["Anisotropy"].default_value = strength
        rib.inputs["Tangent"].default_value = (0.0, 0.0, 1.0)
        rib.inputs["Rotation"].default_value = orient
        rubbed.inputs[1].default_value = (1230.0, 1230.0, 1230.0 * finish)
        for name, (mat, shader, dye, base) in throats.items():
            ratio, reflection = book.get("duct", {}).get(name, [1.0, 1.0])
            mat.diffuse_color = shader.inputs["Base Color"].default_value = (
                *scale(dye, [ratio] * 3),
                1.0,
            )
            shader.inputs["Specular IOR Level"].default_value = base * reflection
        for m, rough in zip(finishes, book["polish"], strict=True):
            n = tagged(m.node_tree.nodes, "Roughness ± variation")
            n.inputs[2].default_value = rough - 0.5 * n.inputs[1].default_value
            m.roughness = rough
        mul, weight = book["turn"]
        rgb = (*scale(edge_color, [mul, mul, mul]), 1.0)
        edge.inputs["Base Color"].default_value = rgb
        lip.diffuse_color = rgb
        edge.inputs["Specular IOR Level"].default_value = weight

    return adjust


def panel():
    """Folded white fabric in front of the parked car, reflecting the overhead sky."""
    import math

    group = bpy.data.collections["46   •   Filtered sun   /   scrims"]
    mesh = bpy.data.meshes.new("West   /   low muslin")
    board = bpy.data.objects.new(mesh.name, mesh)
    group.objects.link(board)
    mat = bpy.data.materials.new("Diffusion   /   West return")
    mat.use_nodes = True
    mesh.materials.append(mat)
    bs = by_type(mat.node_tree.nodes, "BSDF_PRINCIPLED")
    bs.inputs["Roughness"].default_value = 0.82
    bs.inputs["Specular IOR Level"].default_value = 0.21
    vs = []
    faces = []
    for i in range(9):
        u = i / 8
        for j in range(33):
            v = j / 32
            vs.append(
                (
                    v - 0.5,
                    0.026 * (v - 0.5) ** 2 + 0.012 * math.sin(u * 6.28) * math.cos(v * 26.8),
                    u - 0.5 + 0.012 * math.sin(v * 15.3),
                )
            )
            if i and j:
                p = i * 33 + j
                faces.append([p - 34, p - 33, p, p - 1])
    mesh.from_pydata(vs, [], faces)
    mesh.update()
    board.display_type = "WIRE"

    def configure(values):
        angle, r, width, lo, hi, dye, tilt = values
        d = math.radians(angle)
        board.location = (-2.848 + r * math.cos(d), r * math.sin(d), (lo + hi) / 2)
        board.rotation_euler = (math.radians(tilt), 0, d + math.pi / 2)
        board.scale = (width, 1, hi - lo)
        mat.diffuse_color = bs.inputs["Base Color"].default_value = (*dye, 1.0)

    return configure


def prepare(stage="daylight"):
    front = panel()
    car = polished()
    rig = reflection(bpy.context.scene) if stage == "daylight" else None

    def configure(book):
        front(book["bounce"])
        car(book)
        if rig:
            rig(book)
        bpy.context.view_layer.update()

    return configure
