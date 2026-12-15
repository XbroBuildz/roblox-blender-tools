"""Screen positions of both fighters' heads for every frame (for overhead name tags).
blender -b fight_keyed.blend -P hud_track.py -- out.json"""
import bpy, sys, json, time
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
out = sys.argv[sys.argv.index("--") + 1]
sc = bpy.context.scene
rigs = [bpy.data.objects[n] for n in sc["rig_order"]]
cam = sc.camera
res = []
t0 = time.time()
for f in range(sc.frame_start, sc.frame_end + 1):
    sc.frame_set(f)
    cam_ = sc.camera
    cp = cam_.matrix_world.translation
    row = []
    for r in rigs:
        hb = r.pose.bones["Head"]
        top = r.matrix_world @ hb.tail
        pel = r.matrix_world @ r.pose.bones["LowerTorso"].head
        v = world_to_camera_view(sc, cam_, top)
        v2 = world_to_camera_view(sc, cam_, top + cam_.matrix_world.to_3x3() @ Vector((0, 1, 0)))
        dist = (top - cp).length
        row.append([round(v.x, 4), round(v.y, 4), round(v.z, 3), round(dist, 3), round(v2.y - v.y, 4)])          # last: 1 stud in frame heights
    res.append(row)
json.dump(dict(start=sc.frame_start, rigs=[r.name for r in rigs], lens=cam.data.lens, heads=res), open(out, "w"))
print("TRACKED", len(res), "frames in %.0f s" % (time.time() - t0))
