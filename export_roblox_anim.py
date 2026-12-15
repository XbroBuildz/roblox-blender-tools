"""
Blender -> Roblox: bake the R15 rig animation(s) in a .blend into Roblox
KeyframeSequence files (.rbxmx) that Studio's Animation Editor and Moon Animator 2
can open, plus a Command Bar snippet that places the rigs where they stand in Blender.

Usage:
  blender -b scene.blend -P export_roblox_anim.py -- OUTDIR [--fps 30] [--loop]
          [--rigs R15_Rig=FighterA,R15_Rig.001=FighterB] [--start N] [--end N] [--prefix FightA]

What carries over: every joint rotation, plus body movement (Root joint translation),
including movement from parents such as the ring orbit. What doesn't: bone scale
(the squash & stretch), because Roblox Motor6Ds cannot scale.

Math: an R15 Motor6D has Part1 = Part0 * C0 * Transform * C1^-1. In a default R15
rig C0/C1 carry no rotation, so Transform's rotation is the child part's rotation
relative to its parent part. Root (HumanoidRootPart -> LowerTorso) also carries
translation, measured about the hip pivot. Blender armature space (+Y forward, Z up)
maps to Roblox (-Z forward, Y up) by (x, y, z) -> (x, z, -y).
"""
import bpy, sys, os, math
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if not argv:
    raise SystemExit("usage: ... -- OUTDIR [--fps 30] [--rigs A=Name,B=Name] [--loop]")
OUT = os.path.abspath(argv[0])
opts = {"--fps": "30", "--rigs": "", "--start": None, "--end": None, "--prefix": ""}
LOOP = "--loop" in argv
i = 1
while i < len(argv):
    if argv[i] in opts:
        opts[argv[i]] = argv[i + 1]
        i += 2
    else:
        i += 1

scene = bpy.context.scene
SRC_FPS = scene.render.fps / scene.render.fps_base
F0 = int(opts["--start"] or scene.frame_start)
F1 = int(opts["--end"] or scene.frame_end)
OUT_FPS = float(opts["--fps"])
STEP = max(1, round(SRC_FPS / OUT_FPS))

PARENTS = {
    "LowerTorso": "HumanoidRootPart",
    "UpperTorso": "LowerTorso",
    "Head": "UpperTorso",
    "LeftUpperArm": "UpperTorso", "LeftLowerArm": "LeftUpperArm", "LeftHand": "LeftLowerArm",
    "RightUpperArm": "UpperTorso", "RightLowerArm": "RightUpperArm", "RightHand": "RightLowerArm",
    "LeftUpperLeg": "LowerTorso", "LeftLowerLeg": "LeftUpperLeg", "LeftFoot": "LeftLowerLeg",
    "RightUpperLeg": "LowerTorso", "RightLowerLeg": "RightUpperLeg", "RightFoot": "RightLowerLeg",
}
PARTS = list(PARENTS)

# Blender (x, y, z) -> Roblox (x, z, -y)
C = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
C_INV = C.inverted()


def to_rbx(m):
    return C @ m @ C_INV


def rot_only(m):
    q = m.to_3x3().normalized().to_quaternion().normalized()
    return q.to_matrix().to_4x4()


# ---------- pick rigs ----------
rigs = []
if opts["--rigs"]:
    for pair in opts["--rigs"].split(","):
        obj, _, label = pair.partition("=")
        rigs.append((bpy.data.objects[obj.strip()], (label or obj).strip()))
else:
    for o in bpy.data.objects:
        if o.type == "ARMATURE" and all(p in o.data.bones for p in PARTS):
            ad = o.animation_data
            rigs.append((o, (ad.action.name if ad and ad.action else o.name).replace(".", "_")))
if not rigs:
    raise SystemExit("no R15 rigs found")

for rig, label in rigs:
    b = rig.data.bones
    if b["RightUpperArm"].head_local.x <= b["LeftUpperArm"].head_local.x:
        print(f"WARNING {label}: right arm is not on +X; the rig may be mirrored")

# ---------- sample ----------
frames = list(range(F0, F1 + 1, STEP))
if frames[-1] != F1:
    frames.append(F1)

ring_top = float(scene.get("ring_top", 0.0))
WORLD_ORIGIN = Matrix.Translation((0, 0, ring_top))

data = {label: [] for _, label in rigs}           # label -> [(time, {part: Matrix})]
check = {label: [] for _, label in rigs}          # label -> [(frame, {part: (head, tail) in F space})]
ref = {}                                          # label -> F (rig world matrix at the first frame)
pivot = {}                                        # label -> {part: rest head in armature space}

for fi, f in enumerate(frames):
    scene.frame_set(f)
    for rig, label in rigs:
        mw = rig.matrix_world.copy()
        if label not in ref:
            ref[label] = mw.copy()
            pivot[label] = {p: rig.data.bones[p].head_local.copy() for p in PARTS}
        F_inv = ref[label].inverted()
        G = {}
        pts = {}
        for p in PARTS:
            pb = rig.pose.bones[p]
            bone = rig.data.bones[p]
            B = F_inv @ mw @ pb.matrix                       # bone in reference rig space
            G[p] = B @ bone.matrix_local.inverted()          # rest -> current, rig space
            pts[p] = (B @ Vector((0, 0, 0)), B @ Vector((0, bone.length, 0)))
        poses = {}
        for p in PARTS:
            par = PARENTS[p]
            if par == "HumanoidRootPart":
                J = Matrix.Translation(pivot[label][p])
                g = G[p].to_translation()
                Gn = Matrix.Translation(g) @ rot_only(G[p])
                T = J.inverted() @ Gn @ J
            else:
                T = rot_only(G[par]).inverted() @ rot_only(G[p])
            poses[p] = to_rbx(T)
        data[label].append(((f - F0) / SRC_FPS, poses))
        if fi % 10 == 0:
            check[label].append((f, pts))
    if fi % 60 == 0:
        print(f"  sampled frame {f}/{F1}", flush=True)


# ---------- self-check: rebuild the pose in Roblox space from the exported joints ----------
def fk(label, poses):
    W = {"HumanoidRootPart": Matrix.Identity(4)}
    for p in PARTS:
        h = to_rbx(Matrix.Translation(pivot[label][p])).to_translation()
        J = Matrix.Translation(h)
        if PARENTS[p] == "HumanoidRootPart":
            W[p] = J @ poses[p] @ J.inverted()
        else:
            W[p] = W[PARENTS[p]] @ J @ poses[p] @ J.inverted()
    return W


for rig, label in rigs:
    worst = 0.0
    total = 0.0
    n = 0
    by_time = {round(t * SRC_FPS) + F0: poses for t, poses in data[label]}
    for f, pts in check[label]:
        W = fk(label, by_time[f])
        for p in PARTS:
            bone = rig.data.bones[p]
            rest_tail = to_rbx(Matrix.Translation(bone.tail_local)).to_translation()
            got = W[p] @ rest_tail
            want = (C @ pts[p][1].to_4d()).to_3d()
            e = (got - want).length
            worst = max(worst, e)
            total += e
            n += 1
    print(f"CHECK {label}: mean joint error {total / n:.3f} studs, worst {worst:.3f} studs "
          f"(differences come from squash/stretch scale, which Roblox can't play)")


# ---------- write .rbxmx ----------
def cf_xml(m, name="CFrame"):
    t = m.to_translation()
    r = m.to_3x3()
    vals = [("X", t.x), ("Y", t.y), ("Z", t.z)]
    for a in range(3):
        for b in range(3):
            vals.append((f"R{a}{b}", r[a][b]))
    body = "".join(f"<{k}>{v:.6g}</{k}>" for k, v in vals)
    return f'<CoordinateFrame name="{name}">{body}</CoordinateFrame>'


CHILDREN = {"HumanoidRootPart": []}
for p in PARTS:
    CHILDREN.setdefault(p, [])
    CHILDREN[PARENTS[p]].append(p)

_ref_counter = [0]


def referent():
    _ref_counter[0] += 1
    return f"RBX{_ref_counter[0]:08X}"


def pose_xml(name, poses, out):
    m = poses.get(name, Matrix.Identity(4))
    out.append(f'<Item class="Pose" referent="{referent()}"><Properties>'
               f'{cf_xml(m)}<token name="EasingDirection">0</token><token name="EasingStyle">0</token>'
               f'<string name="Name">{name}</string><float name="Weight">1</float></Properties>')
    for c in CHILDREN[name]:
        pose_xml(c, poses, out)
    out.append("</Item>")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


os.makedirs(OUT, exist_ok=True)
prefix = opts["--prefix"]
written = []
for rig, label in rigs:
    seq_name = f"{prefix}_{label}" if prefix else label
    out = ['<roblox xmlns:xmime="http://www.w3.org/2005/05/xmlmime" '
           'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
           'xsi:noNamespaceSchemaLocation="http://www.roblox.com/roblox.xsd" version="4">',
           f'<Item class="KeyframeSequence" referent="{referent()}"><Properties>'
           f'<bool name="Loop">{"true" if LOOP else "false"}</bool>'
           f'<string name="Name">{esc(seq_name)}</string>'
           f'<token name="Priority">2</token></Properties>']
    for t, poses in data[label]:
        out.append(f'<Item class="Keyframe" referent="{referent()}"><Properties>'
                   f'<string name="Name">Keyframe</string><float name="Time">{t:.6g}</float></Properties>')
        pose_xml("HumanoidRootPart", poses, out)
        out.append("</Item>")
    out.append("</Item></roblox>")
    path = os.path.join(OUT, f"{seq_name}.rbxmx")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(out))
    written.append((label, seq_name, path))
    print(f"WROTE {path}  ({len(data[label])} keyframes, {data[label][-1][0]:.2f} s, "
          f"{os.path.getsize(path) / 1e6:.1f} MB)")


# ---------- placement snippet ----------
def cf_lua(m):
    t = m.to_translation()
    r = m.to_3x3()
    nums = [t.x, t.y, t.z] + [r[a][b] for a in range(3) for b in range(3)]
    return "CFrame.new(" + ", ".join(f"{v:.4f}" for v in nums) + ")"


lines = [
    "-- Paste into Studio's Command Bar after inserting the rigs and the .rbxmx files.",
    "-- 1) Rename each rig Model in Workspace to the name on the left (or edit the names here).",
    "-- 2) Set CENTER to where the middle of the fight floor should be.",
    "local CENTER = CFrame.new(0, 0, 0)",
    "local FIGHTERS = {",
]
for rig, label in rigs:
    # hip joint at the first frame, in Roblox world space relative to the floor centre
    J = WORLD_ORIGIN.inverted() @ ref[label] @ Matrix.Translation(pivot[label]["LowerTorso"])
    J = Matrix.Translation(J.to_translation()) @ rot_only(J)
    seq = next(s for l, s, _ in written if l == label)
    lines.append(f'    {{ model = "{label}", anim = "{seq}", hip = {cf_lua(to_rbx(J))} }},')
lines += [
    "}",
    "local ServerStorage = game:GetService(\"ServerStorage\")",
    "local saves = ServerStorage:FindFirstChild(\"RBX_ANIMSAVES\") or Instance.new(\"Model\")",
    "saves.Name = \"RBX_ANIMSAVES\"; saves.Parent = ServerStorage",
    "for _, f in FIGHTERS do",
    "    local m = workspace:FindFirstChild(f.model)",
    "    if not m then warn(\"No model named \" .. f.model .. \" in Workspace\") continue end",
    "    local hrp = m:FindFirstChild(\"HumanoidRootPart\")",
    "    local root = m:FindFirstChild(\"LowerTorso\") and m.LowerTorso:FindFirstChild(\"Root\")",
    "    if not (hrp and root) then warn(f.model .. \" is not an R15 rig\") continue end",
    "    -- line the hip joint up with Blender, then keep the root anchored for animating",
    "    local hrpCF = CENTER * f.hip * root.C0:Inverse()",
    "    m:PivotTo(hrpCF * hrp.CFrame:ToObjectSpace(m:GetPivot()))",
    "    hrp.Anchored = true",
    "    -- file the KeyframeSequence where the Animation Editor's Load menu looks",
    "    local seq = workspace:FindFirstChild(f.anim, true) or ServerStorage:FindFirstChild(f.anim, true)",
    "    if seq and seq:IsA(\"KeyframeSequence\") then",
    "        local slot = saves:FindFirstChild(m.Name) or Instance.new(\"ObjectValue\")",
    "        slot.Name = m.Name; slot.Value = m; slot.Parent = saves",
    "        seq.Parent = slot",
    "        print(\"Ready: \" .. m.Name .. \" -> \" .. seq.Name)",
    "    else",
    "        warn(\"Insert \" .. f.anim .. \".rbxmx first (right-click Workspace > Insert from File)\")",
    "    end",
    "end",
]
lua_path = os.path.join(OUT, f"{prefix + '_' if prefix else ''}place_rigs.lua")
with open(lua_path, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
print(f"WROTE {lua_path}")
