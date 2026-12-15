"""
A Production is one animated scene being built: the Blender scene, the characters, the beat grid,
the list of story events (hits, landings, power-ups...), and the project's settings.

A project's choreography file creates one, keys the characters with moves, fills in a few
project hooks (cameras, slow-mo moments...) and calls `finish()`, which runs the whole pipeline:
bake -> keep bodies apart -> effects -> cameras -> look -> compositor -> slow-mo -> sound -> save.
"""
import json
import math
import os
import random

import bpy
from mathutils import Vector

from .core import Fighter


class Beats:
    """The beat grid. b(k) = frame of beat k; after `slow_after` beats the spacing is stretched by `slow`."""

    def __init__(self, fps, bpm, slow=1.0, slow_after=0.0):
        self.fps, self.bpm, self.slow, self.slow_after = fps, bpm, slow, slow_after
        self.BEAT = fps * 60 / bpm

    def warp(self, k):
        a = self.slow_after
        return k if k <= a else a + (k - a) * self.slow

    def b(self, k):
        return int(round(self.warp(k) * self.BEAT)) + 1

    def binv(self, fr):
        w = (fr - 1) / self.BEAT
        a = self.slow_after
        return w if w <= a else a + (w - a) / self.slow


def xy(p):
    return Vector((p["x"], p["y"], 0))


def aim_dir(a, t):
    v = xy(a.opp.pose_at(t)) - xy(a.pose_at(t))
    return v.normalized() if v.length > 1e-4 else Vector((1, 0, 0))


class Production:
    def __init__(self, project_dir, out_blend, out_wav):
        self.project_dir = project_dir
        self.cfg = json.load(open(os.path.join(project_dir, "project.json"), encoding="utf-8"))
        cfg = self.cfg
        self.out_blend, self.out_wav = out_blend, out_wav
        self.scene = scene = bpy.context.scene
        self.here = os.path.dirname(os.path.abspath(bpy.data.filepath))     # the set's folder (assets live here)
        self.fps = cfg.get("fps", 60)
        self.top = scene[cfg.get("ground_prop", "ring_top")]
        self.maxf = cfg.get("max_frames", 3000)
        random.seed(cfg.get("seed", 4))
        scene.render.fps = self.fps
        bt = cfg.get("beats", {})
        self.beats = Beats(self.fps, bt.get("bpm", 128), bt.get("slow", 1.0), bt.get("slow_after", 0.0))
        self.b, self.binv, self.BEAT = self.beats.b, self.beats.binv, self.beats.BEAT

        rigs = [bpy.data.objects[n] for n in scene["rig_order"]]
        self.chars = cfg["characters"]                       # [{tag, name, tint, wash, pan}, ...] in rig order
        self.fighters = {}
        for c, rig in zip(self.chars, rigs):
            self.fighters[c["tag"]] = Fighter(c["tag"], rig, self.top, self.maxf)
        self.order = [self.fighters[c["tag"]] for c in self.chars]
        if any(c.get("reweight") for c in self.chars):        # clothing stuck to the wrong bones
            from . import clothing
            clothing.run(self)
        if len(self.order) == 2:
            self.order[0].opp, self.order[1].opp = self.order[1], self.order[0]
        self.tint = {c["tag"]: tuple(c["tint"]) for c in self.chars}
        self.wash = {c["tag"]: tuple(c["wash"]) for c in self.chars}
        self.pan = {c["tag"]: c.get("pan", 0.0) for c in self.chars}
        self.events = []          # dicts: frame, kind, pos, dir, attacker, power, hs, hand, thru, tags
        self.N = None

        # ---- project hooks (filled in by the choreography before finish())
        self.grapple = []         # (f0, f1): frames where bodies may touch (no separation)
        self.slowmo = []          # frames that get a slow-motion lead-in
        self.cuts = []            # (frame, shot kwargs) camera cuts
        self.rising = []          # (f0, f1, tag): aura embers
        self.extra_ghosts = []    # (tag, frame): afterimages besides the automatic ones
        self.aura_keys = {c["tag"]: [(1, 0.0)] for c in self.chars}
        self.music_align = None   # story frame that should land on a downbeat
        self.sound_cues = []      # callables(sound) run after the event sounds
        self.marks = {}           # name -> story frame, exported (in output frames) for the HUD / tools
        self.props = []           # held / placed props (see props.py)
        self.blade_trails = []    # (prop, f0, f1, tag): extra blade smears for swings that log no event
        self.silhouettes = []     # (f0, f1, colour, fade_to): black cut-out frames on a solid colour (silhouette.py)
        self.auras = []           # (prop name, "glitch" / "shine"): weapon auras (auras.py)
        self.smear = "ribbon"     # "crescent": wide crescent smears + sword effects (sword_fx.py)
        self.Fm = None            # story frame -> output frame (set by the slow-mo stage)

    # ------------------------------------------------------------ helpers for choreography
    def __getitem__(self, tag):
        return self.fighters[tag]

    def path(self, *p):
        return os.path.join(self.here, *p)

    def event(self, frame, kind, pos, dir, attacker, power, hs, hand, thru, tags=None):
        e = dict(frame=frame, kind=kind, pos=pos, dir=dir, attacker=attacker, power=power, hs=hs, hand=hand, thru=thru)
        if tags is not None:
            e["tags"] = tags
        self.events.append(e)
        return e

    def stage(self, t):
        """Midpoint, angle and distance between the two characters at frame t."""
        A, B = self.order
        g, p = xy(A.pose_at(t)), xy(B.pose_at(t))
        v = p - g
        return (g + p) / 2, math.atan2(v.y, v.x), v.length

    def prop(self, name, model="katana", **kw):
        """Make a prop from a built-in model (props.MODELS) and add it to the scene."""
        from . import props
        obj, tip, base = props.MODELS[model](name, **kw)
        p = props.Prop(self, name, obj, tip, base)
        self.props.append(p)
        return p

    # ------------------------------------------------------------ the pipeline
    def finish(self, end):
        from . import camera, compositor, fx, hud, props, separation, slowmo, sound
        from .looks import load as load_look
        for f in self.order:
            f.K(end, "io", meta={"keep_yaw": True})
        self.N = N = end
        assert N <= self.maxf, N
        for f in self.order:
            f.N = N
        self.scene.frame_start, self.scene.frame_end = 1, N
        if self.cfg.get("life"):
            from . import life
            life.prepare(self)
        separation.bake_apart(self)
        if getattr(self, "tails", None):                      # tail physics over the baked bodies
            from . import tail
            tail.run(self)
        props.bake(self)
        fx.run(self)
        props.effects(self)
        camera.run(self)
        look = self.cfg.get("look")
        if look:
            load_look(look)(self)
        compositor.run(self)
        if self.silhouettes:
            from . import silhouette
            silhouette.run(self)
        slowmo.run(self)
        sound.run(self)
        hud.export(self)
        self.scene.frame_set(1)
        bpy.ops.wm.save_as_mainfile(filepath=self.out_blend)
        print("Saved", self.out_blend)
