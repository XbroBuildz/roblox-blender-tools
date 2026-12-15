"""Set look: dark hall, two teal spotlights through haze, floor fog (for boxing_ring_v2)."""
import math
import os
import random
import wave

import bpy
import numpy as np
from mathutils import Quaternion, Vector

from ..core import clamp, copy_pose, smooth


def run(pr):
    G, P = pr.order
    events, TOP, N, FPS, scene = pr.events, pr.top, pr.N, pr.fps, pr.scene
    # ================================================================ ARENA LOOK: dark hall, teal spotlights through haze
    def scale_mat(name, k, tint=(1, 1, 1)):
        m = bpy.data.materials.get(name)
        if not m or not m.use_nodes:
            return
        for nd in m.node_tree.nodes:
            if nd.type == "VALTORGB":
                for el in nd.color_ramp.elements:
                    c = el.color
                    el.color = (c[0] * k * tint[0], c[1] * k * tint[1], c[2] * k * tint[2], 1)
            elif nd.type == "BSDF_PRINCIPLED" and not nd.inputs["Base Color"].links:
                c = nd.inputs["Base Color"].default_value
                nd.inputs["Base Color"].default_value = (c[0] * k * tint[0], c[1] * k * tint[1], c[2] * k * tint[2], 1)


    floor_obj = bpy.data.objects.get("RingFloor")
    if floor_obj and floor_obj.data.materials:
        scale_mat(floor_obj.data.materials[0].name, 0.16, (0.8, 1.0, 0.95))      # dark canvas, faint logo
    for nm, k in (("Apron", 0.25), ("ApronStripe", 0.25), ("CornerRed", 0.35), ("CornerBlue", 0.3), ("CornerWhite", 0.12),
                  ("RopeRed", 0.3), ("RopeWhite", 0.1), ("RopeBlue", 0.25), ("Post", 0.25), ("PaintedBrick", 0.25),
                  ("BenchWood", 0.3), ("BagLeatherRed", 0.4)):
        scale_mat(nm, k)
    gym_floor = bpy.data.objects.get("GymFloor")
    if gym_floor and gym_floor.data.materials:
        scale_mat(gym_floor.data.materials[0].name, 0.3)
    for nm, strength, col in (("WindowGlow", 0.0, None), ("LampBulb", 30.0, (0.75, 1.0, 0.95, 1))):
        m = bpy.data.materials.get(nm)
        if m:
            bs = m.node_tree.nodes["Principled BSDF"]
            bs.inputs["Emission Strength"].default_value = strength
            if col:
                bs.inputs["Emission Color"].default_value = col
    world = scene.world
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.002, 0.004, 0.005, 1)
    TEAL = (0.42, 1.0, 0.86)
    for o in bpy.data.objects:
        if o.type != "LIGHT":
            continue
        if o.name.startswith("WindowLight") or o.name.startswith("CanvasBounce"):
            o.data.energy = 0.0
        elif o.name.startswith("Pendant"):
            o.data.energy *= 0.3
            o.data.color = (0.7, 1.0, 0.93)
    lc = bpy.data.collections.get("Lights")


    def add_light(name, kind, loc, aim, energy, color, size=1.0, spot=None, size_y=None):
        d = bpy.data.lights.new(name, kind)
        d.energy, d.color = energy, color
        if kind == "AREA":
            d.size = size
            if size_y:
                d.shape, d.size_y = "RECTANGLE", size_y
        else:
            d.shadow_soft_size = size
            if spot:
                d.spot_size, d.spot_blend = math.radians(spot), 0.35
        o = bpy.data.objects.new(name, d)
        o.location = loc
        o.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        lc.objects.link(o)
        return o


    # the two big beams from the upper corners (what you see cutting through the haze)
    add_light("BeamLeft", "SPOT", (-21, 13, TOP + 15), (-1.5, 0, TOP + 1), 9000, TEAL, size=0.6, spot=40)
    add_light("BeamRight", "SPOT", (21, 13, TOP + 15), (1.5, 0, TOP + 1), 9000, TEAL, size=0.6, spot=40)
    # what actually lights the fighters: soft teal-white from above, a neutral fill from the camera side, warm rims
    add_light("RingSoftbox", "AREA", (0, 0, TOP + 12.5), (0, 0, TOP), 1500, (0.8, 1.0, 0.95), size=7, size_y=7)
    add_light("KeyFront", "AREA", (0, -15, TOP + 7.5), (0, 0, TOP + 3), 1100, (1.0, 0.97, 0.92), size=10, size_y=5)
    add_light("RimRed", "AREA", (-11, 9, TOP + 7), (0, 0, TOP + 3), 700, (1.0, 0.8, 0.62), size=4)
    add_light("RimBlue", "AREA", (11, 9, TOP + 7), (0, 0, TOP + 3), 700, (0.55, 0.9, 1.0), size=4)
    # thicker haze so the beams read, plus a low fog bank drifting over the canvas
    dust_o = bpy.data.objects.get("Dust")
    if dust_o and dust_o.data.materials:
        for nd in dust_o.data.materials[0].node_tree.nodes:
            if nd.type == "PRINCIPLED_VOLUME":
                nd.inputs["Density"].default_value = 0.007
                nd.inputs["Color"].default_value = (0.75, 0.95, 0.9, 1)
    fog_m = bpy.data.materials.new("FloorFog")
    fog_m.use_nodes = True
    fn, fl_ = fog_m.node_tree.nodes, fog_m.node_tree.links.new
    fn.clear()
    fo = fn.new("ShaderNodeOutputMaterial")
    fv = fn.new("ShaderNodeVolumePrincipled")
    ftex = fn.new("ShaderNodeTexNoise")
    ftex.inputs["Scale"].default_value = 0.35
    framp = fn.new("ShaderNodeValToRGB")
    framp.color_ramp.elements[0].position, framp.color_ramp.elements[1].position = 0.45, 0.75
    fmul = fn.new("ShaderNodeMath")
    fmul.operation = "MULTIPLY"
    fmul.inputs[1].default_value = 0.02
    fl_(ftex.outputs["Fac"], framp.inputs[0])
    fl_(framp.outputs[0], fmul.inputs[0])
    fl_(fmul.outputs[0], fv.inputs["Density"])
    fv.inputs["Color"].default_value = (0.7, 0.95, 0.9, 1)
    fl_(fv.outputs[0], fo.inputs["Volume"])
    import bmesh as _bm
    _b = _bm.new()
    _bm.ops.create_cube(_b, size=1.0)
    fog_me = bpy.data.meshes.new("FloorFog")
    _b.to_mesh(fog_me)
    _b.free()
    fog_o = bpy.data.objects.new("FloorFog", fog_me)
    fog_o.scale = (30, 30, 1.6)
    fog_o.location = (0, 0, TOP + 0.8)
    fog_o.data.materials.append(fog_m)
    fog_o.visible_shadow = False
    lc.objects.link(fog_o)
    scene.view_settings.exposure = 0.35
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.5
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.eevee.taa_render_samples = 16
