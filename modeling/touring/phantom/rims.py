"""Compare meridians and turned finishes in one light field, without compositing."""

import bpy as b
import numpy as np

s = b.context.scene
O = s.objects


def local(me):
    q = np.empty(len(me.vertices) * 3, "f")
    me.vertices.foreach_get("co", q)
    return q.reshape(-1, 3).astype(float) * 1000


def commit(me, v):
    me.vertices.foreach_set("co", np.ascontiguousarray(v * 0.001, "f").ravel())
    me.update()


def shape(code):
    m = O["Day • Centre keys " + code].data
    v = local(m)
    r = np.hypot(v[:, 0], v[:, 2])
    assert len(v) == 13 * 18 * 30 and r.min() > 121.61
    side = 1.0 if code[-1] == "R" else -1.0

    def change(t):
        slope, entry, stop, lift, scale = t
        # Preserve the inner overlap skirt. Vary the ramp over the finger.
        # Integral of a smooth capped linear gradient (millimetres).
        x = r - entry
        x = np.where(x < 0.0, 0.0, np.where(x < 3.0, x * x / 6.0, x - 1.5))
        h = stop - entry - 3.0
        x = np.where(x < h, x, np.where(x < h + 3.0, x - (x - h) ** 2 / 6.0, h + 1.5))
        p = v.copy()
        p[:, 1] += side * (lift - slope * x)
        phi = np.arctan2(v[:, 2], v[:, 0])
        center = phi.reshape(13, 18, 30)[:, :, [7]].repeat(30, axis=2).ravel()
        a = phi + (scale - 1) * np.arctan2(np.sin(phi - center), np.cos(phi - center))
        p[:, 0], p[:, 2] = r * np.cos(a), r * np.sin(a)
        commit(m, p)

    return change


def polish(material, values):
    m = b.data.materials["Foundry • " + material]
    val, rough, metal, coat, dirness = values
    bs = next(k for k in m.node_tree.nodes if k.type == "BSDF_PRINCIPLED")
    rgb = tuple(
        v * val
        for v in {
            "Satin key": (1.0, 0.991, 1.078),
            "Polished face": (1.0, 0.997, 1.083),
            "Brilliant cut": (1.0, 1.053, 1.237),
            "Spun platinum": (1.0, 0.992, 1.096),
            "Machined return": (1.0, 0.99, 1.05),
        }[material]
    )
    m.diffuse_color = (*rgb, 1.0)
    m.roughness = rough
    m.metallic = metal
    for k, val in [
        ("Base Color", m.diffuse_color),
        ("Anisotropic", dirness),
        ("Metallic", metal),
        ("Coat Roughness", coat),
    ]:
        bs.inputs[k].default_value = val
    roughness = bs.inputs["Roughness"].links[0].from_node
    roughness.inputs[2].default_value = rough - 0.5 * roughness.inputs[1].default_value


def face_shape(code):
    m = O["Day • Pierced disc " + code].data
    v = local(m)
    r = np.hypot(v[:, 0], v[:, 2])
    side = 1.0 if code[-1] == "R" else -1.0
    wt = 127.5 if code[0] == "F" else 142.5
    d = side * v[:, 1] - wt

    def c(x):
        x = x.clip(0, 1)
        return x * x * (3.0 - 2.0 * x)

    def change(t):
        # Relax the steep shoulder into a longer rise, keeping the bead and hub.
        rails = np.array([130, 160, 170, 178, 190, 202, 218, 247, 269, 283])
        adjust = np.interp(r, rails, t["rise"])
        lift = c((d + 35.0) / 18.0)
        p = v.copy()
        p[:, 1] -= side * adjust * lift
        commit(m, p)

    return change


def install(settings):
    ops = list(map(shape, ("FL", "FR", "RL", "RR")))
    land = list(map(face_shape, ("FL", "FR", "RL", "RR")))

    def setup(p):
        for label, values in p["metals"].items():
            polish(label, values)
        for act in ops:
            act(p["finger"])
        for act in land:
            act(p)
        b.context.view_layer.update()

    setup(settings)
