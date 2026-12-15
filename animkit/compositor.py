"""Compositor: impact frames (black/white flashes), colour washes in the attacker's colour, lens fringe."""
import math
import os
import random
import wave

import bpy
import numpy as np
from mathutils import Quaternion, Vector

from .core import clamp, copy_pose, smooth


def run(pr):
    G, P = pr.order
    events, TOP, N, FPS, scene = pr.events, pr.top, pr.N, pr.fps, pr.scene
    # ================================================================ COMPOSITOR: impact frames, flashes, colour fringe
    nt = scene.node_tree
    cn, cl = nt.nodes, nt.links
    comp = next(n for n in cn if n.type == "COMPOSITE")
    src = comp.inputs[0].links[0].from_socket
    lensd = cn.new("CompositorNodeLensdist")
    lensd.use_fit = True
    bw = cn.new("CompositorNodeRGBToBW")
    ramp = cn.new("CompositorNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.04
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.004, 1)    # impact frame: everything dark goes black...
    ramp.color_ramp.elements[1].position = 0.2
    ramp.color_ramp.elements[1].color = (3, 3, 3, 1)            # ...and whatever the light catches goes pure white
    ramp2 = cn.new("CompositorNodeValToRGB")
    ramp2.color_ramp.interpolation = "CONSTANT"
    ramp2.color_ramp.elements[0].position = 0.0
    ramp2.color_ramp.elements[0].color = (0.03, 0.0, 0.0, 1)
    ramp2.color_ramp.elements[1].position = 0.2
    ramp2.color_ramp.elements[1].color = (1.0, 0.93, 0.85, 1)
    mix_inv = cn.new("CompositorNodeMixRGB")
    mix_pos = cn.new("CompositorNodeMixRGB")
    mix_white = cn.new("CompositorNodeMixRGB")
    mix_white.inputs[2].default_value = (1, 1, 1, 1)
    cl.new(src, lensd.inputs["Image"])
    cl.new(lensd.outputs[0], bw.inputs[0])
    cl.new(bw.outputs[0], ramp.inputs[0])
    cl.new(bw.outputs[0], ramp2.inputs[0])
    cl.new(lensd.outputs[0], mix_inv.inputs[1])
    cl.new(ramp.outputs[0], mix_inv.inputs[2])
    cl.new(mix_inv.outputs[0], mix_pos.inputs[1])
    cl.new(ramp2.outputs[0], mix_pos.inputs[2])
    cl.new(mix_pos.outputs[0], mix_white.inputs[1])
    mix_tint = cn.new("CompositorNodeMixRGB")
    mix_tint.blend_type = "MULTIPLY"
    cl.new(mix_white.outputs[0], mix_tint.inputs[1])
    cl.new(mix_tint.outputs[0], comp.inputs[0])
    WASH = pr.wash
    tint_k = [(1, 0.0)]
    for e in sorted(events, key=lambda e: e["frame"]):
        if e["kind"] in ("big", "bigblock", "launch", "ko", "clash", "slam", "power", "shove") or \
                (e["kind"] == "bladeclash" and e["power"] >= 1.8):
            t = e["frame"]
            mix_tint.inputs[2].default_value = WASH[e["attacker"]] if e["kind"] != "clash" else (1.0, 0.8, 0.5, 1)
            mix_tint.inputs[2].keyframe_insert("default_value", frame=t - 1)
            mix_tint.inputs[2].keyframe_insert("default_value", frame=t + 12 + e["hs"])
            tint_k += [(t - 1, 0.0), (t + 1, 0.8), (t + 2 + e["hs"], 0.7), (t + 12 + e["hs"], 0.0)]


    def nkey(sock, pts):
        for fr, val in pts:
            sock.default_value = val
            sock.keyframe_insert("default_value", frame=fr)


    inv_k, pos_k, white_k, disp_k = [(1, 0.0)], [(1, 0.0)], [(1, 0.0)], [(1, 0.0)]
    for e in sorted(events, key=lambda e: e["frame"]):
        t, k = e["frame"], e["kind"]
        if k in ("clash", "ko", "launch", "slam"):
            inv_k += [(t - 1, 0.0), (t, 1.0), (t + 1, 0.0)]
            if k == "ko":
                inv_k += [(t + 5, 0.0), (t + 6, 1.0), (t + 7, 0.0)]
        elif k in ("big", "bigblock") or (k == "bladeclash" and e["power"] >= 1.8):
            inv_k += [(t - 1, 0.0), (t, 1.0), (t + 1, 0.0)]
        if k in ("face", "body", "big", "clash", "ko", "launch", "bigblock", "land", "bladeclash"):
            amp = {"face": 0.012, "body": 0.012}.get(k, 0.04)
            white_k += [(t - 1, 0.0), (t + 3 if k in ("clash", "ko", "launch") else t, amp), (t + 7, 0.0)]
            d = {"face": 0.03, "body": 0.03}.get(k, 0.07)
            disp_k += [(t - 1, 0.0), (t, d), (t + 10 + e["hs"], 0.0)]
    nkey(mix_inv.inputs[0], inv_k)
    nkey(mix_pos.inputs[0], pos_k)
    nkey(mix_white.inputs[0], sorted(white_k))
    nkey(mix_tint.inputs[0], sorted(tint_k))
    nkey(lensd.inputs["Dispersion"], sorted(disp_k))
    for fc in nt.animation_data.action.fcurves:
        const = "mix_inv" if False else None
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    for node in (mix_inv, mix_pos):                                # impact frames switch on and off instantly
        path = node.inputs[0].path_from_id("default_value")
        for fc in nt.animation_data.action.fcurves:
            if fc.data_path == path:
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT"
