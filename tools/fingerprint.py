"""Fingerprint a built scene so a rebuild can be checked against it.
blender -b scene.blend -P fingerprint.py -- out.npz [every]"""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]
out, every = a[0], int(a[1]) if len(a) > 1 else 3
sc = bpy.context.scene
rigs = [bpy.data.objects[n] for n in sc["rig_order"]]
bones = []
cams = []
frames = list(range(sc.frame_start, sc.frame_end + 1, every))
for f in frames:
    sc.frame_set(f)
    row = []
    for r in rigs:
        for pb in r.pose.bones:
            row.append(np.array(r.matrix_world @ pb.matrix).ravel())
    bones.append(np.concatenate(row))
    c = sc.camera
    cams.append(np.concatenate([np.array(c.matrix_world).ravel(), [c.data.lens]]))
fx = bpy.data.collections.get("FX")
names = sorted(o.name for o in fx.objects) if fx else []
mk = [(m.name, m.frame, m.camera.name if m.camera else "") for m in sorted(sc.timeline_markers, key=lambda m: m.frame)]
np.savez_compressed(out, frames=np.array(frames), bones=np.array(bones), cams=np.array(cams),
                    fx=np.array(names), markers=np.array([f"{a}|{b}|{c}" for a, b, c in mk]),
                    end=np.array([sc.frame_end]), nobj=np.array([len(bpy.data.objects)]))
print("FINGERPRINT", out, len(frames), "frames", len(names), "fx objects", len(mk), "markers")
