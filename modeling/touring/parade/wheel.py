"""Tyre compounds and turned hub finishes of the loaded, parked vehicle.

Coatings, tint and tool directions are visual hypotheses. The mesh, letter
spacing, tread indexing and contact patch of the approved model are retained.
A tyre number list holds pigment ratio, roughness, specular level, coat,
coat roughness, anisotropy. Metal lists hold base grey, roughness,
anisotropy, coating roughness and metalness. Enamel lists give linear RGB,
metalness, roughness, coat weight, coat roughness and coat IOR.
"""

import bpy as b
import numpy as np

O = b.context.scene.objects


def rubber_layer(mat):
    tree = mat.node_tree
    bs = tree.nodes["Principled BSDF"].inputs
    tint = next(n for n in tree.nodes if n.label == "Carbon black")
    col = [tuple(tint.inputs[k].default_value) for k in (1, 2)]
    q = bs["Roughness"].links[0].from_node
    s = bs["Specular IOR Level"]
    if q.label.startswith("Satin bed"):
        q = q.inputs[2].links[0].from_node
        s = s.links[0].from_node.inputs[2]
    assert q.operation == "MULTIPLY_ADD" and not s.is_linked

    def put(values):
        ratio, rough, spec, coat, finish, anisotropy = values
        for k, rgb in zip((1, 2), col):
            tint.inputs[k].default_value = (*(v * ratio for v in rgb[:3]), 1.0)
        mat.diffuse_color = (*(4 * v * ratio for v in col[0][:3]), 1.0)
        mat.roughness = rough
        q.inputs[2].default_value = rough - 0.5 * q.inputs[1].default_value
        s.default_value = spec
        bs["Coat Weight"].default_value = coat
        bs["Coat Roughness"].default_value = finish
        bs["Anisotropic"].default_value = anisotropy
        mat.node_tree.update_tag()

    return put


def plated(mat):
    n = mat.node_tree
    bs = next(k for k in n.nodes if k.type == "BSDF_PRINCIPLED").inputs
    q = bs["Roughness"].links[0].from_node
    assert not bs["Base Color"].is_linked

    def put(values):
        grey, rough, anisotropy, sheen, metal = values
        rgb = (grey, grey * 0.992, grey * 1.096, 1.0)
        mat.diffuse_color = bs["Base Color"].default_value = rgb
        q.inputs[2].default_value = rough - 0.5 * q.inputs[1].default_value
        mat.roughness = rough
        bs["Anisotropic"].default_value = anisotropy
        bs["Coat Roughness"].default_value = sheen
        bs["Metallic"].default_value = mat.metallic = metal
        n.update_tag()

    return put


def inserts():
    # The two ribbed mould inserts flank the brand bed. Split at existing
    # non-ribbed rubber without cutting a patch across the continuous lands.
    cap = b.data.materials["Foundry • Burnished panel"].copy()
    cap.name = "Foundry • Satin trim insert"
    for side in ("FL", "FR"):
        tire = O["Tyre " + side]
        origin = O["Day • Pierced disc " + side].matrix_world.translation
        me = tire.data
        xyz = np.empty((len(me.vertices), 3), "f")
        me.vertices.foreach_get("co", xyz.ravel())
        x, y, z = (xyz + np.array(tire.location - origin)).T
        station = np.degrees(np.arctan2(z, x if side == "FL" else -x)) % 360
        ix = me.materials.find("Foundry • Burnished panel")
        other = len(me.materials)
        me.materials.append(cap)
        ids = np.empty(len(me.polygons), "i")
        me.polygons.foreach_get("material_index", ids)
        assert ix == 4 and len(ids) == len(station) == 151 * 84 * 11
        # The split lies entirely inside the blank between the two die inserts.
        # No boundary is painted across an insert. Both sides use their own hand.
        assert not np.any((ids == ix) & (station > 115) & (station < 150))
        sel = (ids == ix) & (station < 135.0)
        assert 1000 < sum(sel) < 9000
        ids[sel] = other
        me.polygons.foreach_set("material_index", ids)
        me.update()
    return rubber_layer(cap)


def streamline(mat):
    bs = mat.node_tree.nodes["Principled BSDF"].inputs
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    tex = next(n for n in nodes if n.label == "Rubber grain").inputs["Vector"].links[0].from_socket
    shift = nodes.new("ShaderNodeVectorMath")
    shift.operation = "ADD"
    shift.location = (-1130, -820)
    shift.inputs[1].default_value = (0.0, 0.0, 0.0136)
    link(tex, shift.inputs[0])
    curl = nodes.new("ShaderNodeVectorMath")
    curl.operation = "CROSS_PRODUCT"
    curl.location = (-900, -820)
    curl.inputs[1].default_value = (0.0, 1.0, 0.0)
    link(shift.outputs[0], curl.inputs[0])
    norm = nodes.new("ShaderNodeVectorTransform")
    norm.location = (-680, -820)
    norm.vector_type = "VECTOR"
    norm.convert_from = "OBJECT"
    norm.convert_to = "WORLD"
    link(curl.outputs[0], norm.inputs[0])
    link(norm.outputs[0], bs["Tangent"])
    return bs["Anisotropic Rotation"]


def grooves(mat):
    # Use the original eleven point cross section of each of the 84 blocks.
    # Recesses are sheltered from road dust. The smooth shoulder where each
    # groove ends and the continuous crown must stay unmarked.
    field = "Protected sipes"
    for code in ("FL", "FR", "RL", "RR"):
        me = O["Tyre " + code].data
        row = np.arange(151)
        band = np.interp(row, [0, 88, 92, 97, 99, 101, 102, 150], [0, 0, 0.9, 1, 0.93, 0.42, 0, 0])
        profile = np.array([1.0, 1.0, 0.91, 0.62, 0.232, 0.0, 0.0, 0.232, 0.62, 0.91, 1.0])
        f = (band[:, None] * np.tile(profile, 84)[None, :]).astype("f")
        assert f.size == len(me.vertices) and not me.attributes.get(field)
        m = me.attributes.new(field, "FLOAT", "POINT")
        m.data.foreach_set("value", f.ravel())
        me.update()
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    inputs = nodes["Principled BSDF"].inputs
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_name = attr.label = field
    attr.location = (-1400, -690)
    tint = nodes.new("ShaderNodeMixRGB")
    tint.blend_type = "MULTIPLY"
    tint.label = "Sipe base"
    tint.location = (-208, 664)
    feed = inputs["Base Color"].links[0].from_socket
    link(attr.outputs["Fac"], tint.inputs[0])
    link(feed, tint.inputs[1])
    link(tint.outputs[0], inputs["Base Color"])
    scale = nodes.new("ShaderNodeMath")
    scale.operation = "MULTIPLY_ADD"
    scale.location = (-460, -552)
    scale.label = "Unpolished shoulders"
    link(attr.outputs["Fac"], scale.inputs[0])
    link(scale.outputs[0], inputs["Specular IOR Level"])

    def set_values(v):
        col, spec, base = v
        tint.inputs[2].default_value = (col, col, col, 1.0)
        scale.inputs[1].default_value = spec - base
        scale.inputs[2].default_value = base

    return set_values


def hub_finish():
    def finish(name):
        mat = b.data.materials["Foundry • " + name]
        bs = mat.node_tree.nodes["Principled BSDF"].inputs

        def put(settings):
            r, g, blue, metal, rough, coat, gloss, ior = settings
            mat.diffuse_color = bs["Base Color"].default_value = (r, g, blue, 1.0)
            mat.roughness = bs["Roughness"].default_value = rough
            mat.metallic = bs["Metallic"].default_value = metal
            bs["Coat Weight"].default_value = coat
            bs["Coat Roughness"].default_value = gloss
            bs["Coat IOR"].default_value = ior
            mat.node_tree.update_tag()

        return put

    return {
        "resin": finish("Inkwell"),
        "letters": finish("Letters"),
        "inlay": finish("Vermilion inlay"),
        "seal": finish("Enamel"),
    }


def setup():
    if not __debug__ or any(
        "Protected sipes" in O["Tyre " + code].data.attributes for code in ("FL", "FR", "RL", "RR")
    ):
        raise ValueError("Use an unmodified Touring car with checks enabled")
    mats = b.data.materials

    def layer(label):
        return mats["Foundry • " + label]

    def rear(label):
        orig = layer(label)
        new = orig.copy()
        new.name = "Foundry • Wide " + label
        for code in ("RL", "RR"):
            tire = O["Tyre " + code]
            assert tire.data.users == 1
            ix = tire.data.materials.find(orig.name)
            assert ix >= 0
            tire.data.materials[ix] = new
        return new

    slots = {
        "tread": rubber_layer(layer("Tread rubber")),
        "ribbed": rubber_layer(layer("Burnished panel")),
        "cap": plated(layer("Spun platinum")),
        "wide": rubber_layer(rear("Moulded rubber")),
        "finish": rubber_layer(rear("Burnished panel")),
    }
    slots["foil"] = rubber_layer(layer("Dark relief"))
    slots.update(hub_finish())
    slots["keys"] = plated(layer("Satin key"))
    slots["mirror"] = plated(layer("Polished face"))
    slots["edge"] = plated(layer("Brilliant cut"))
    slots["plain"] = rubber_layer(layer("Moulded rubber"))
    satin = layer("Wide Burnished panel").node_tree.nodes["Principled BSDF"].inputs

    slots["crest"] = inserts()
    r = streamline(layer("Wide Moulded rubber"))
    hand = streamline(layer("Moulded rubber"))
    g = grooves(layer("Tread rubber"))
    tint = next(n for n in layer("Moulded rubber").node_tree.nodes if n.label == "Vulcanised bloom")
    ink = next(n for n in layer("Tread rubber").node_tree.nodes if n.label == "Carbon black")

    def install(p):
        tint.inputs[2].default_value = (*p["bloom"], 1.0)
        for key, set_value in slots.items():
            set_value(p[key])
        for k in (1, 2):
            ink.inputs[k].default_value[2] *= p["blue"]
        satin["Anisotropic Rotation"].default_value = p["backspin"]
        hand.default_value = p["frontspin"]
        r.default_value = p["rotation"]
        g([*p["sipe"], p["tread"][2]])
        b.context.view_layer.update()

    return install
