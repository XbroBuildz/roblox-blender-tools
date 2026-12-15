"""Look for set_canyon.blend: red droplets and dust motes drifting through the air around the fight."""
import math
import random

import bpy
from mathutils import Vector


def _disc(name, r=1.0, n=10):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(0, 0, 0)] + [(math.cos(2 * math.pi * i / n) * r, 0, math.sin(2 * math.pi * i / n) * r)
                                  for i in range(n)], [], [(0, i + 1, (i + 1) % n + 1) for i in range(n)])
    return me


def drift(pr, name, mesh, mat, count, cols, size, speed, radius=16.0, height=(0.2, 9.0), seed=3):
    """Particles floating slowly through a cylinder around the fight for the whole video."""
    rng = random.Random(seed)
    k, N, TOP = pr.fxkit, pr.N, pr.top
    for i in range(count):
        a, r = rng.uniform(0, 2 * math.pi), radius * math.sqrt(rng.random())
        p0 = Vector((math.cos(a) * r, math.sin(a) * r, TOP + rng.uniform(*height)))
        v = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.1, 0.6))).normalized() * \
            speed * rng.uniform(0.5, 1.5)
        o = k.new_obj(name, mesh, mat)
        s = size * rng.uniform(0.5, 1.4)
        o.scale = (s, s, s * rng.uniform(0.8, 1.6))
        o.rotation_euler = (rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(0, 6.28))
        pts = []
        for t in range(1, N + 1, 30):
            w = Vector((math.sin(t * 0.013 + i), math.cos(t * 0.011 + i * 1.3), 0)) * 0.6
            pts.append((t, tuple(p0 + v * (t / pr.fps) + w)))
        k.keys(o, "location", pts)
        c = rng.choice(cols)
        k.keys(o, "color", [(1, (*c, 0.9))])


def run(pr):
    k = pr.fxkit
    drift(pr, "Droplet", _disc("FXDroplet"), k.M_GLOW, 70, [(0.9, 0.05, 0.05), (0.6, 0.02, 0.02)], 0.09, 0.25)
    drift(pr, "Mote", k.PUFF, k.M_DUST, 50, [(0.5, 0.25, 0.12)], 0.05, 0.15, seed=4)
    print("look canyon: drifting droplets and motes")
