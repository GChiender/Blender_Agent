"""Removable lamps and luminous diffusion panels outside the car for interior photographs."""

from mathutils import Vector
import bpy

SET = "52   •   Cabin sitting"


def install():
    if bpy.data.collections.get(SET):
        raise ValueError("Cabin lights are already installed")
    studio = bpy.data.collections.new(SET)
    bpy.context.scene.collection.children.link(studio)

    def panel(title, position, aim, power, width, height, tint):
        lamp = bpy.data.lights.new(title, "AREA")
        lamp.energy = power
        lamp.shape = "RECTANGLE"
        lamp.size = width
        lamp.size_y = height
        lamp.color = tint
        ob = bpy.data.objects.new(title, lamp)
        studio.objects.link(ob)
        ob.location = position
        ob.rotation_euler = (Vector(aim) - Vector(position)).to_track_quat("-Z", "Y").to_euler()
        return ob

    # The top edge picks up a warm incident light. No view-ray shortcuts,
    # camera-space textures, holdouts or compositing.
    def silk(title, origin, half, h, watts):
        v = Vector(origin)
        a = Vector(half)
        dz = Vector((0, 0, h * 0.5))
        m = bpy.data.meshes.new(title)
        m.from_pydata([v - a - dz, v + a - dz, v + a + dz, v - a + dz], [], [(0, 1, 2, 3)])
        cloth = bpy.data.materials.new(title)
        cloth.use_nodes = True
        tree = cloth.node_tree
        nodes = tree.nodes
        nodes.remove(nodes.get("Principled BSDF"))
        tex = nodes.new("ShaderNodeTexCoord")
        tex.location = (-755, 90)
        axes = nodes.new("ShaderNodeSeparateXYZ")
        axes.location = (-560, 90)
        tree.links.new(tex.outputs["Generated"], axes.inputs[0])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.location = (-360, 90)
        ramp.color_ramp.elements[0].color = (0.43, 0.32, 0.218, 1.0)
        ramp.color_ramp.elements[1].color = (1.0, 0.965, 0.86, 1.0)
        tree.links.new(axes.outputs["Z"], ramp.inputs[0])
        e = nodes.new("ShaderNodeEmission")
        e.location = (5, 90)
        e.inputs[1].default_value = watts
        tree.links.new(ramp.outputs[0], e.inputs[0])
        tree.links.new(e.outputs[0], nodes["Material Output"].inputs[0])
        m.materials.append(cloth)
        ob = bpy.data.objects.new(title, m)
        studio.objects.link(ob)

    silk("Parade | Side diffusion", (0.55, -2.59, 1.66), (2.6, 0.0, 0.0), 2.52, 5.3)
    silk("Parade | Front diffusion", (-4.18, 0, 1.78), (0.0, 3.55, 0.0), 3.01, 3.37)
    panel(
        "Parade | Seat contour",
        (0.07, -2.36, 1.47),
        (0.78, 0.406, 0.705),
        512,
        1.68,
        1.08,
        (1.0, 0.967, 0.925),
    )
    panel(
        "Parade | Soft return",
        (-0.028, 1.82, 1.42),
        (0.84, -0.111, 0.748),
        39,
        0.81,
        1.19,
        (0.863, 0.915, 1.0),
    )
    studio.hide_render = True
    studio.hide_viewport = True
    return studio
