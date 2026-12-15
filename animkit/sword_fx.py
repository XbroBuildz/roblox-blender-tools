"""
Sword-fight effects in the style of fast Roblox sword animations (switch on with pr.smear = "crescent"):
- crescent smears: a wide solid arc in the fighter's colour with a white core, on every swing, gone in a few frames
- star flares: long thin spikes that flash out of every blade-on-blade contact
- flash-cut: a thin white line slashed across the whole screen along a dash
- dust pillars: a column of dust that shoots up where someone lands hard
- spin discs: the glowing disc of a blade spun as a shield (Swords.spin_guard)
- tip sparkles: a twinkle riding on the tip of each blade
"""
import math
import random

import bpy
from mathutils import Vector


def _spike_mesh(name, length=1.0, width=0.035):
    """A long thin double-ended spike along X (a stretched octahedron)."""
    v = [(length, 0, 0), (-length, 0, 0), (0, width, 0), (0, -width, 0), (0, 0, width), (0, 0, -width)]
    f = [(0, 2, 4), (0, 4, 3), (0, 3, 5), (0, 5, 2), (1, 4, 2), (1, 3, 4), (1, 5, 3), (1, 2, 5)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    return me


def _disc_mesh(name, r0, r1, seg=40):
    verts, faces = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        verts += [(r0 * math.cos(a), r0 * math.sin(a), 0), (r1 * math.cos(a), r1 * math.sin(a), 0)]
    for i in range(seg):
        j = (i + 1) % seg
        faces.append((2 * i, 2 * j, 2 * j + 1, 2 * i + 1))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    return me


def crescent(pr, p, t, hs, col, back=6, width=0.9, core=True):
    """A wide crescent swept by the blade over the last `back` frames: coloured arc plus a white core near the tip.
    Shown for the swing and the hit-stop, then gone in 3 frames."""
    k = pr.fxkit
    t = max(2, min(pr.N, t))
    fr = [max(1, t - back + i) for i in range(back + 1)]
    tip = [p.rec["tip"][f] for f in fr]
    if (tip[-1] - tip[0]).length < 0.8:
        return
    for layer, (w0, ext, c, a0) in enumerate(((width, 0.35, col, 0.95), (0.38, 0.22, (1.0, 1.0, 1.0), 1.0))):
        if layer == 1 and not core:
            continue
        verts, faces = [], []
        for i, f in enumerate(fr):
            a, b_ = p.rec["base"][f], p.rec["tip"][f]
            u = (i + 0.5) / (back + 1)
            w = w0 * math.sin(math.pi * u) ** 0.5 * (0.35 + 0.65 * u)          # thickest just behind the blade
            out = b_ + (b_ - a).normalized() * ext * (0.4 + 0.6 * u)
            verts += [tuple(out.lerp(a, min(0.92, w))), tuple(out)]
        for i in range(back):
            faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
        me = bpy.data.meshes.new("FXCrescent")
        me.from_pydata(verts, [], faces)
        o = k.new_obj("Crescent", me, k.M_GLOW if layer else k.M_TRAIL)
        mod = o.modifiers.new("Smooth", "SUBSURF")
        mod.levels = mod.render_levels = 2
        t0 = t - back + 1
        fo = 4 if layer else 9                                         # the white core goes first, the colour lingers
        k.keys(o, "color", [(t0, (*c, a0)), (t + hs, (*c, a0 * 0.9)), (t + hs + fo // 3, (*c, a0 * 0.5)),
                            (t + hs + fo, (*c, 0.0))])
        # and it thins as it fades: shrink toward the blade's last edge
        piv = p.rec["base"][t].lerp(p.rec["tip"][t], 0.8)
        o.location = piv
        me.transform(__import__("mathutils").Matrix.Translation(-piv))
        k.keys(o, "scale", [(t + hs, (1.0, 1.0, 1.0)), (t + hs + fo, (0.55, 0.55, 0.55))])
        k.show(o, t0, t + hs + fo)


def star_flare(pr, pos, t, size, col=(1.0, 1.0, 1.0), life=5):
    """Three long spikes crossing at the contact point: reads as a sharp star from any camera angle."""
    k = pr.fxkit
    rot0 = (random.uniform(0, 6.3), random.uniform(0, 6.3), random.uniform(0, 6.3))
    for i in range(3):
        o = k.new_obj("Flare", SPIKE, k.M_GLOW)
        o.location = pos
        o.rotation_euler = (rot0[0] + i * 1.05, rot0[1] + i * 0.7, rot0[2] + i * 2.1)
        ln = size * (1.0 if i == 0 else 0.65)
        k.keys(o, "scale", [(t, (ln * 0.3, 1.4, 1.4)), (t + 1, (ln, 1.0, 1.0)), (t + life, (ln * 1.2, 0.2, 0.2))])
        k.keys(o, "color", [(t, (*col, 1.0)), (t + life, (*col, 0.0))])
        k.show(o, t, t + life)


def flashcut(pr, a_tag, t, hs, col):
    """A thin white line slashed through the dash path, far past both ends, with a coloured echo."""
    k = pr.fxkit
    A = pr[a_tag]
    p0 = A.rec["ut"][max(1, t - 14)]
    p1 = A.rec["ut"][min(pr.N, t + hs + 10)]
    d = p1 - p0
    if d.length < 1.0:
        return
    mid = (p0 + p1) / 2 + Vector((0, 0, 0.2))
    half = d.length / 2 + 6.0
    q = d.normalized().to_track_quat("X", "Z")
    for c, w, dz, life in (((1, 1, 1), 1.0, 0.0, 5 + hs), (col, 2.2, -0.12, 7 + hs)):
        o = k.new_obj("FlashCut", SPIKE, k.M_GLOW)
        o.location = mid + Vector((0, 0, dz))
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = q
        k.keys(o, "scale", [(t, (half * 0.2, w, w)), (t + 1, (half, w, w)), (t + life, (half * 1.05, 0.05, 0.05))])
        k.keys(o, "color", [(t, (*c, 1.0)), (t + life - 2, (*c, 0.9)), (t + life, (*c, 0.0))])
        k.show(o, t, t + life)


def dust_pillar(pr, pos, t, height=4.0, n=14, size=0.8, life=34):
    """A column of dust that shoots straight up from a hard landing."""
    k = pr.fxkit
    for i in range(n):
        a = random.uniform(0, 2 * math.pi)
        r = random.uniform(0.1, 0.6)
        base = pos + Vector((math.cos(a) * r, math.sin(a) * r, 0.1))
        top = base + Vector((math.cos(a) * r * 0.8, math.sin(a) * r * 0.8, height * random.uniform(0.45, 1.0)))
        o = k.new_obj("DustPillar", k.PUFF, k.M_DUST)
        s = size * random.uniform(0.6, 1.2)
        k.keys(o, "location", [(t, tuple(base)), (t + 5, tuple(base.lerp(top, 0.75))), (t + life, tuple(top))])
        k.keys(o, "scale", [(t, (s * 0.3,) * 3), (t + 5, (s,) * 3), (t + life, (s * 1.8,) * 3)])
        g = random.uniform(0.6, 0.8)
        k.keys(o, "color", [(t, (g, g * 0.95, g * 0.88, 0.7)), (t + life, (g, g * 0.95, g * 0.88, 0.0))])
        k.show(o, t, t + life)


def spin_disc(pr, tag, t0, t1, col):
    """The disc swept by a blade spun as a shield: follows the hand, faces along the spin axis, flickers."""
    k = pr.fxkit
    p = [q for q in pr.props if q.rec and q.held_by(tag, (t0 + t1) // 2)]
    if not p:
        return
    p = p[0]
    r1 = (p.tip - p.base).length + p.base.length
    o = k.new_obj("SpinDisc", _disc_mesh("FXSpinDisc", r1 * 0.25, r1), k.M_TRAIL)
    o.rotation_mode = "QUATERNION"
    for t in range(t0, t1 + 1):
        a0, a1 = p.rec["tip"][t] - p.rec["base"][t], p.rec["tip"][min(pr.N, t + 1)] - p.rec["base"][min(pr.N, t + 1)]
        nrm = a0.cross(a1)
        if nrm.length < 1e-4:
            continue
        o.location = p.rec["mat"][t].translation
        o.rotation_quaternion = nrm.normalized().to_track_quat("Z", "Y")
        o.keyframe_insert("location", frame=t)
        o.keyframe_insert("rotation_quaternion", frame=t)
    k.keys(o, "color", [(t0, (*col, 0.0)), (t0 + 2, (*col, 0.45))] +
           [(t, (*col, 0.32 + 0.14 * ((t // 2) % 2))) for t in range(t0 + 4, t1 - 2, 2)] +
           [(t1, (*col, 0.0))])
    k.show(o, t0, t1)


def tip_sparkle(pr, p, col):
    """A small twinkling star parented to the blade tip for the whole video."""
    k = pr.fxkit
    o = k.new_obj("TipSparkle", k.STAR[0], k.M_GLOW)
    o.parent = p.obj
    o.location = p.tip
    o.color = (*col, 0.9)
    for t in range(1, pr.N + 1, 4):
        s = 0.16 + 0.1 * math.sin(t * 0.9) ** 2
        o.scale = (s, s, s)
        o.rotation_euler = (0, t * 0.4, 0)
        o.keyframe_insert("scale", frame=t)
        o.keyframe_insert("rotation_euler", frame=t)


def ground(pr):
    """Dust kicked up by dashes and landings, and scuff marks where a foot slides along the floor."""
    k = pr.fxkit
    TOP, N = pr.top, pr.N
    n_dust = n_land = n_scuff = 0
    lands = []
    for f in pr.order:
        pel = f.rec["pel"]
        last_dash = last_land = -99
        for t in range(3, N - 2):
            v = pel[t + 1] - pel[t - 1]
            hv = Vector((v.x, v.y, 0)) * 0.5
            hv0 = (Vector((pel[t].x - pel[t - 2].x, pel[t].y - pel[t - 2].y, 0))) * 0.5
            feet = [f.rec["footL"][t], f.rec["footR"][t]]
            low = min(p_.z for p_ in feet) < TOP + 0.25
            # a dash starts: the hips suddenly move fast along the floor
            if low and hv.length > 0.3 and hv0.length < 0.22 and t - last_dash > 50:
                back = max(feet, key=lambda p_: -(p_ - pel[t]).dot(hv))
                k.dust(Vector((back.x, back.y, TOP)), t, 7, 1.3, size=0.42, life=30, away=-hv.normalized())
                last_dash, n_dust = t, n_dust + 1
            # a landing: falling fast, then stopped
            vz0, vz1 = pel[t].z - pel[t - 2].z, pel[t + 2].z - pel[t].z
            fell = max(pel[x_].z for x_ in range(max(1, t - 24), t + 1)) - pel[t].z
            if vz0 < -0.14 and vz1 > -0.03 and fell > 1.0 and t - last_land > 40:
                at = Vector((pel[t].x, pel[t].y, TOP))
                k.dust(at, t, 10, 2.0, size=0.55, life=34)
                last_land, n_land = t, n_land + 1
                lands.append((f.tag, t))
        # scuffs: a foot on the floor sliding for a while leaves a dark streak that fades over a few seconds
        for side in ("footL", "footR"):
            ft = f.rec[side]
            run_ = []
            for t in range(2, N):
                on = ft[t].z < TOP + 0.09 and (Vector((ft[t].x - ft[t - 1].x, ft[t].y - ft[t - 1].y, 0))).length > 0.035
                if on:
                    run_.append(t)
                    continue
                if len(run_) >= 5 and n_scuff < 40:
                    a_, b_ = ft[run_[0]], ft[run_[-1]]
                    d = Vector((b_.x - a_.x, b_.y - a_.y, 0))
                    if d.length > 0.35:
                        sd = Vector((-d.y, d.x, 0)).normalized() * 0.16
                        z = TOP + 0.012
                        P0, P1 = Vector((a_.x, a_.y, z)), Vector((b_.x, b_.y, z))
                        me = bpy.data.meshes.new("FXScuff")
                        me.from_pydata([tuple(P0 - sd * 0.4), tuple(P0 + sd * 0.4), tuple(P1 + sd), tuple(P1 - sd)],
                                       [], [(0, 1, 2, 3)])
                        o = k.new_obj("Scuff", me, k.M_DUST)
                        t0, t1 = run_[0], run_[-1] + 150
                        k.keys(o, "color", [(t0, (0.03, 0.025, 0.02, 0.0)), (run_[-1], (0.03, 0.025, 0.02, 0.55)),
                                            (t1, (0.03, 0.025, 0.02, 0.0))])
                        k.show(o, t0, t1)
                        n_scuff += 1
                run_ = []
    print(f"ground fx: {n_dust} dash dusts, {n_land} landing dusts, {n_scuff} scuff marks; landings at {lands}")


def run(pr):
    """Everything above, driven by the sword events (called from props.effects)."""
    global SPIKE
    SPIKE = _spike_mesh("FXSpike")
    k = pr.fxkit
    n0 = len(k.fx.objects)
    byname = {p.name: p for p in pr.props}
    for e in pr.events:
        hand, tags = e.get("hand", ""), e.get("tags", [])
        col = pr.tint[e["attacker"]]
        if hand.startswith("blade:") and hand[6:] in byname and "delayed" not in tags:
            crescent(pr, byname[hand[6:]], e["frame"], e["hs"], col, back=e.get("back", 6),
                     width=1.0 if e["kind"] in ("big", "launch", "ko") else 0.85)
        if e["kind"] == "bladeclash":
            star_flare(pr, e["pos"], e["frame"], 1.6 + 0.7 * e["power"], life=4 + min(e["hs"], 6))
        elif e["kind"] in ("big", "launch", "ko"):
            star_flare(pr, e["pos"], e["frame"], 2.4 + 0.6 * e["power"], col=(1.0, 0.95, 0.85), life=5 + e["hs"])
        if "flashcut" in tags:
            flashcut(pr, e["attacker"], e["frame"], e["hs"], col)
        if "pillar" in tags:
            dust_pillar(pr, e["pos"], e["frame"])
    for tag, t0, t1 in getattr(pr, "spin_discs", []):
        spin_disc(pr, tag, t0, t1, pr.tint[tag])
    for p in pr.props:
        owner = next((tag for tag in pr.tint if p.held_by(tag, 1)), None)
        if owner:
            tip_sparkle(pr, p, pr.tint[owner])
    if getattr(pr, "ground_fx", True):
        ground(pr)
    print("sword fx:", len(k.fx.objects) - n0, "objects")
