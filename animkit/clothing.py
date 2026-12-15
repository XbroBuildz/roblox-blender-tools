"""
Layered clothing that came out of Roblox stuck to the wrong bones (a kimono whose sleeves follow the chest, a skirt
whose right half follows the right leg) gets re-attached: every vertex follows the body parts it is nearest to.
Sleeves end up on the arms, the skirt on the hips with a little of each thigh, the collar on the chest.

    project.json, per character:  "reweight": ["Handle7"]
"""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

PARTS = ["Head", "UpperTorso", "LowerTorso", "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm",
         "RightLowerArm", "RightHand", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg", "RightLowerLeg",
         "RightFoot"]
LEG = {"LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg", "RightLowerLeg", "RightFoot"}


def _body_trees(rig):
    """A KD tree over each body-part mesh (in world space), so we can ask 'how far is this point from the left arm'."""
    trees = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or o.name.split(".")[0] not in PARTS:
            continue
        p = o.parent
        while p is not None and p != rig:
            p = p.parent
        if p != rig:
            continue
        vs = [o.matrix_world @ v.co for v in o.data.vertices]
        # densify: add the face centres too, the parts are low-poly boxes
        vs += [o.matrix_world @ f.center for f in o.data.polygons]
        kd = KDTree(len(vs))
        for i, v in enumerate(vs):
            kd.insert(v, i)
        kd.balance()
        trees[o.name.split(".")[0]] = kd
    return trees


def reweight(rig, mesh_name, falloff=0.35, leg_share=0.4, skip=("LeftLowerArm", "LeftHand", "RightLowerArm", "RightHand")):
    mesh = next(o for o in bpy.data.objects if o.type == "MESH" and o.name.split(".")[0] == mesh_name
                and o.parent is not None and (o.parent == rig or o.parent.parent == rig))
    trees = {n: t for n, t in _body_trees(rig).items() if n not in skip}   # a robe never follows the forearms
    names = list(trees)
    groups = {}
    for nm in names:
        groups[nm] = mesh.vertex_groups.get(nm) or mesh.vertex_groups.new(name=nm)
    before = {}
    for v in mesh.data.vertices:
        for g in v.groups:
            if g.weight > 0.3:
                n = mesh.vertex_groups[g.group].name
                before[n] = before.get(n, 0) + 1
    # clear every old deform weight
    for g in list(mesh.vertex_groups):
        g.remove(range(len(mesh.data.vertices)))
    after = {}
    mw = mesh.matrix_world
    for v in mesh.data.vertices:
        w = mw @ v.co
        d = np.array([trees[n].find(w)[2] for n in names])
        order = np.argsort(d)[:3]
        dmin = d[order[0]]
        ws = {}
        for i in order:
            x = np.exp(-(d[i] - dmin) / falloff)
            if x > 0.05:
                ws[names[i]] = x
        # anything on a leg also hangs from the hips, so a skirt flares instead of splitting with the thighs
        leg = sum(x for n, x in ws.items() if n in LEG)
        if leg > 0:
            tot = sum(ws.values())
            for n in list(ws):
                if n in LEG:
                    ws[n] *= leg_share
            ws["LowerTorso"] = ws.get("LowerTorso", 0.0) + leg / tot * (1 - leg_share) * tot
        s = sum(ws.values())
        for n, x in ws.items():
            groups[n].add([v.index], float(x / s), "REPLACE")
        top = max(ws, key=ws.get)
        after[top] = after.get(top, 0) + 1
    top = lambda c: ", ".join(f"{k} {v}" for k, v in sorted(c.items(), key=lambda x: -x[1])[:6])
    print(f"clothing {rig.name}/{mesh.name}: before [{top(before)}] -> after [{top(after)}]")


def run(pr):
    for c in pr.chars:
        for m in c.get("reweight", []):
            reweight(pr[c["tag"]].rig, m)
