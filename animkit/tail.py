"""
Tail physics: a rigid accessory (a tail, a ponytail, a scarf end) gets a chain of bones and swings like a real one -
it trails the hips, overshoots when they stop, sways a little when standing still, and sags with gravity.

    pr.tails = [("G", "Handle2")]       # in a choreography, before pr.finish(): Kindred's tail mesh
    # optional per tail: ("G", "Handle2", dict(bones=4, stiff=0.3, damp=0.86, sway=0.06))

Paired ears (one mesh with both ears) are split in two and each gets its own short chain on the head:
    pr.tails += [("G", "Handle8", dict(pair=True, anchor="Head", root_at="tail", prefix="Ear", bones=2, ...))]

Capes and cloaks use the same chain, hung from the upper torso, kept behind the body and above the floor:
    pr.tails += [("P", "Handle8", dict(anchor="UpperTorso", root_at="tail", prefix="Cape", back_only=True,
                                       floor=True, glue=0.12))]

How it works: the mesh is split along its length into `bones` segments (from where it meets the body to its tip),
each segment is weighted to a new bone chained off LowerTorso, and a spring chain (verlet points pulled toward
where a rigid tail would be, lengths kept) is simulated over the baked body motion and written to those bones.
"""
import math

import bmesh  # noqa: F401  (kept for parity with other modules)
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector


def _find_mesh(rig, name):
    for o in bpy.data.objects:
        if o.type == "MESH" and (o.name == name or o.name.startswith(name + ".")):
            p = o.parent
            while p is not None and p != rig:
                p = p.parent
            if p == rig:
                return o
    raise KeyError(f"tail: no mesh {name} under {rig.name}")


def _setup(rig, mesh, n, anchor="LowerTorso", root_at="head", prefix="Tail", glue=0.08):
    """Add bones <prefix>1..n along the mesh and weight it to them. Returns (bone names, rest points in armature space)."""
    to_arm = rig.matrix_world.inverted() @ mesh.matrix_world
    V = np.array([tuple(to_arm @ v.co) for v in mesh.data.vertices])
    lt = rig.data.bones[anchor]
    hip = np.array(tuple(lt.head_local if root_at == "head" else lt.tail_local))
    d0 = np.linalg.norm(V - hip, axis=1)
    near = V[d0 <= np.quantile(d0, 0.03)]
    root = near.mean(0)
    dist = np.linalg.norm(V - root, axis=1)
    u = dist / dist.max()
    pts = [root]
    for k in range(1, n + 1):
        c = k / n
        sel = V[np.abs(u - c) <= (0.06 if k < n else 0.1)]
        if k == n:
            sel = V[u >= 0.9]
        pts.append(sel.mean(0))
    names = [f"{prefix}{k + 1}" for k in range(n)]
    # ---- bones
    prev_active = bpy.context.view_layer.objects.active
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    rig.hide_set(False)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones
    parent = eb[anchor]
    for k, nm in enumerate(names):
        b = eb.get(nm) or eb.new(nm)
        b.head = Vector(pts[k])
        b.tail = Vector(pts[k + 1])
        b.parent = parent
        b.use_connect = k > 0
        b.use_deform = True
        parent = b
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.objects.active = prev_active
    # ---- weights: smooth along the length, the first few % stay on the anchor bone
    groups = {nm: (mesh.vertex_groups.get(nm) or mesh.vertex_groups.new(name=nm)) for nm in names}
    everyone = list(range(len(V)))
    for g in list(mesh.vertex_groups):                 # whatever body part it was glued to before, it isn't now
        if g.name not in names and g.name != anchor:
            g.remove(everyone)
    ltg = mesh.vertex_groups.get(anchor) or mesh.vertex_groups.new(name=anchor)
    for i, uu in enumerate(u):
        x = uu * n
        ws = np.array([max(0.0, 1 - abs(x - (k + 0.5))) for k in range(n)])
        if x < 0.5:
            ws[0] = 1.0
        if x > n - 0.5:
            ws[-1] = 1.0
        ws /= ws.sum()
        keep = max(0.0, 1 - uu / glue)                 # where it meets the body it stays glued to it
        for k, nm in enumerate(names):
            if ws[k] * (1 - keep) > 1e-3:
                groups[nm].add([i], float(ws[k] * (1 - keep)), "REPLACE")
        if ltg is not None:
            ltg.add([i], float(keep), "REPLACE")
    return names, [Vector(p) for p in pts]


def _lt_matrices(rig, N, bone="LowerTorso"):
    """A bone's posed matrix (armature space) on every frame, from the baked action, through its parent chain."""
    act = rig.animation_data.action
    fc = {(c.data_path, c.array_index): c for c in act.fcurves}
    chain = []
    b = rig.data.bones[bone]
    while b is not None:
        chain.append(b)
        b = b.parent
    chain.reverse()                                    # root first
    curves = []
    for b in chain:
        q_ = [fc.get((f'pose.bones["{b.name}"].rotation_quaternion', k)) for k in range(4)]
        l_ = [fc.get((f'pose.bones["{b.name}"].location', k)) for k in range(3)]
        curves.append((b, q_, l_))
    out = [None] * (N + 2)
    for t in range(1, N + 1):
        M, prest = None, None
        for b, q_, l_ in curves:
            q = Quaternion([c.evaluate(t) if c else (1.0 if k == 0 else 0.0) for k, c in enumerate(q_)])
            loc = Vector([c.evaluate(t) if c else 0.0 for c in l_])
            basis = Matrix.Translation(loc) @ q.normalized().to_matrix().to_4x4()
            M = (b.matrix_local if M is None else M @ prest.inverted() @ b.matrix_local) @ basis
            prest = b.matrix_local
        out[t] = M
    out[0], out[N + 1] = out[1], out[N]
    return out


def simulate(pr, tag, mesh_name, bones=4, stiff=0.35, damp=0.78, sway=0.06, gravity=0.004, max_bend=22.0,
             anchor="LowerTorso", root_at="head", prefix="Tail", glue=0.08, back_only=False, floor=False):
    """back_only: it may swing out behind the body but never forward into it (capes).
    floor: its points never go below the canvas."""
    f = pr[tag]
    rig = f.rig
    mesh = _find_mesh(rig, mesh_name)
    names, rest = _setup(rig, mesh, bones, anchor, root_at, prefix, glue)
    N, fps = pr.N, pr.fps
    M = _lt_matrices(rig, N, anchor)
    ml_lt_inv = rig.data.bones[anchor].matrix_local.inverted()
    zf = (rig.matrix_world.inverted() @ Vector((0, 0, pr.top))).z + 0.06 if floor else None
    n_floor = n_back = 0
    attach = [ml_lt_inv @ p for p in rest]                       # rest points in the hips' own frame
    seg = [(rest[k + 1] - rest[k]).length for k in range(bones)]
    g = (rig.matrix_world.to_3x3().inverted() @ Vector((0, 0, -1))).normalized() * gravity
    ks = [stiff * (0.62 ** k) for k in range(bones)]             # stiff at the root, loose at the tip
    pos = [M[1] @ a for a in attach]
    prev = [p.copy() for p in pos]
    path = {nm: np.zeros((N, 4), dtype=np.float32) for nm in names}
    bl = {nm: rig.data.bones[nm] for nm in names}
    for t in range(1, N + 1):
        Mt = M[t]
        side = Mt.to_3x3() @ Vector((1, 0, 0))
        tgt = []
        for k, a in enumerate(attach):
            p = Mt @ a
            if k:                                                # a lazy swish while it hangs there
                p = p + side * (sway * k * math.sin(2 * math.pi * 0.45 * t / fps + 0.8 * k))
            tgt.append(p)
        pos[0] = tgt[0]
        prev[0] = tgt[0].copy()
        for k in range(1, bones + 1):
            v = (pos[k] - prev[k]) * damp
            prev[k] = pos[k].copy()
            pos[k] = pos[k] + v + (tgt[k] - pos[k]) * ks[k - 1] + g
        for _ in range(3):                                       # keep every segment its own length
            for k in range(1, bones + 1):
                d = pos[k] - pos[k - 1]
                L = d.length
                if L > 1e-6:
                    pos[k] = pos[k - 1] + d * (seg[k - 1] / L)
        if back_only:                                            # out behind the body, never into it
            back = (Mt @ ml_lt_inv).to_3x3() @ Vector((0, -1, 0))
            for k in range(1, bones + 1):
                into = (pos[k] - tgt[k]).dot(back)
                if into < -0.02:
                    pos[k] = pos[k] - back * (into + 0.02)
                    prev[k] = prev[k].lerp(pos[k], 0.5)
                    n_back += 1
        if zf is not None:
            for k in range(1, bones + 1):
                if pos[k].z < zf:
                    pos[k].z = zf
                    prev[k] = prev[k].lerp(pos[k], 0.5)
                    n_floor += 1
        # never fold: each segment stays within max_bend (more toward the tip) of where a rigid tail would point
        for k in range(1, bones + 1):
            d = (pos[k] - pos[k - 1]).normalized()
            r = (tgt[k] - tgt[k - 1]).normalized()
            lim = math.radians(max_bend * (0.6 + 0.4 * k))
            ang = d.angle(r, 0.0)
            if ang > lim:
                d = r.slerp(d, lim / ang)
                pos[k] = pos[k - 1] + d * seg[k - 1]
                prev[k] = prev[k].lerp(pos[k], 0.5)              # and lose the energy that tried to fold it
        # bone rotations down the chain
        par = Mt
        par_rest = rig.data.bones[anchor].matrix_local
        for k, nm in enumerate(names):
            b = bl[nm]
            unrot = par @ (par_rest.inverted() @ b.matrix_local)
            want = (pos[k + 1] - pos[k]).normalized()
            loc = (unrot.to_3x3().inverted() @ want).normalized()
            q = Vector((0, 1, 0)).rotation_difference(loc)
            path[nm][t - 1] = (q.w, q.x, q.y, q.z)
            par = unrot @ q.to_matrix().to_4x4()
            par_rest = b.matrix_local
    act = rig.animation_data.action
    frames = np.arange(1, N + 1, dtype=np.float32)
    for nm in names:
        pb = rig.pose.bones[nm]
        pb.rotation_mode = "QUATERNION"
        arr = path[nm]
        for k in range(1, N):                                    # never flip hemispheres between frames
            if np.dot(arr[k], arr[k - 1]) < 0:
                arr[k] = -arr[k]
        for i in range(4):
            fc = act.fcurves.new(f'pose.bones["{nm}"].rotation_quaternion', index=i, action_group=nm)
            fc.keyframe_points.add(N)
            co = np.empty(N * 2, dtype=np.float32)
            co[0::2] = frames
            co[1::2] = arr[:, i]
            fc.keyframe_points.foreach_set("co", co)
            fc.keyframe_points.foreach_set("interpolation", [1] * N)
            fc.update()
    ang = [math.degrees(2 * math.acos(min(1.0, abs(float(v))))) for v in path[names[-1]][:, 0]]
    print(f"{prefix.lower()} {tag}/{mesh.name}: {bones} bones, tip swings up to {max(ang):.0f} deg from rest "
          f"(median {float(np.median(ang)):.0f}); kept behind the body {n_back}x, off the floor {n_floor}x")


def split_sides(rig, name):
    """Split a paired accessory (two ears in one mesh) into <name>_L and <name>_R, by which side of the head each
    vertex is on, so each half can get its own chain. Returns the two new names."""
    src = _find_mesh(rig, name)
    bl, br = rig.data.bones["LeftUpperArm"], rig.data.bones["RightUpperArm"]
    side = (bl.head_local - br.head_local).normalized()        # armature-space "to the left"
    mid = rig.data.bones["Head"].head_local
    to_arm = rig.matrix_world.inverted() @ src.matrix_world
    out = []
    for suf, sgn in (("_L", 1.0), ("_R", -1.0)):
        o = src.copy()
        o.data = src.data.copy()
        o.name = name + suf
        for c in src.users_collection:
            c.objects.link(o)
        bm = bmesh.new()
        bm.from_mesh(o.data)
        gone = [v for v in bm.verts if (to_arm @ v.co - mid).dot(side) * sgn < 0]
        bmesh.ops.delete(bm, geom=gone, context="VERTS")
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()
        out.append(o.name)
    bpy.data.objects.remove(src, do_unlink=True)
    return out


def run(pr):
    for spec in getattr(pr, "tails", []):
        tag, mesh = spec[:2]
        kw = dict(spec[2]) if len(spec) > 2 else {}
        if kw.pop("pair", False):                              # two halves (ears): one chain each
            halves = split_sides(pr[tag].rig, mesh)
            base = kw.pop("prefix", "Ear")
            for nm, sfx in zip(halves, ("L", "R")):
                simulate(pr, tag, nm, prefix=base + sfx, **kw)
            continue
        simulate(pr, tag, mesh, **kw)
