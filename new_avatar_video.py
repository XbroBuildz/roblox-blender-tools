"""
Put Roblox avatars into the island swing scene, and optionally render the video.

Export from Roblox Studio first: load the avatar(s) with the Command Bar, select them,
right-click > Export Selection > save the .obj (keep its textures next to it).

One avatar on the rope swing:
  py new_avatar_video.py --obj "path/to/avatar.obj" --name FriendName --render 720

A couple on the double swing, holding hands (both avatars exported together in one .obj,
or as two separate .obj files):
  py new_avatar_video.py --couple --obj "path/to/both.obj" --name CoupleName --render 720
  py new_avatar_video.py --couple --obj "her.obj" --obj2 "him.obj" --name CoupleName --render 720
  Seat order: whoever stood further left in Studio (lower X) takes the left seat (their own left,
  so they appear on the right from the front camera). Change it with --left-seat <name>.

--render  none     build the Blender project only (~2-4 min)
          preview  plus a quick low-res video (~10 min)
          720      plus the 1280x720 video with music (~40 min on an RTX 4050)
          1080     plus the 1920x1080 video with music (~50-60 min)

Creates  Blender Project/avatars/<name>/
           Island Swing - <name>.blend          the finished scene, textures packed in (Blender 4.2)
           renders/<name>_island_swing_<res>.mp4
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import time

BLENDER = r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.join(os.path.dirname(HERE), "Blender Project")
MUSIC = os.path.join(PROJECT, "renders", "calm_swing_music.wav")
SHOW = ("Rigged", "  ", "ice cream", "holding hands", "oak:", "conifers:", "Wrote", "Saved ", "AVATAR", "RIGS")


def blender(*args, label):
    """Run Blender in the background; stop with a clear message if its script fails."""
    t = time.time()
    print(f"-> {label} ...", flush=True)
    res = subprocess.run([BLENDER, "-b", "--python-exit-code", "1", *args],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    for ln in res.stdout.splitlines():
        if ln.startswith(SHOW) and "File " not in ln and "import " not in ln:
            print("   " + ln)
    if res.returncode != 0:
        print(res.stdout[-3000:])
        print(res.stderr[-3000:])
        sys.exit(f"Step failed: {label}")
    print(f"   done in {time.time() - t:.0f}s", flush=True)
    return res.stdout


def script(name):
    return os.path.join(HERE, name)


def existing(path):
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        sys.exit("OBJ not found: " + path)
    return path


def rig_couple(a, work):
    """Returns the merged two-rig .blend, left seat first."""
    if a.obj2:
        avatars = []
        for i, p in enumerate((existing(a.obj), existing(a.obj2))):
            avatars.append((os.path.splitext(os.path.basename(p))[0], float(i), p))
    else:
        out = blender("--python", script("split_avatars.py"), "--", existing(a.obj), os.path.join(work, "split"),
                      label="Splitting the two avatars")
        avatars = [(m.group(1), float(m.group(2)), m.group(3).strip())
                   for m in re.finditer(r"AVATAR (\S+): .*? x=(-?[\d.]+) -> (.+)", out)]
        if len(avatars) != 2:
            sys.exit(f"Expected exactly 2 avatars in the export, found {len(avatars)}")
    avatars.sort(key=lambda v: v[1])
    if a.left_seat:
        want = a.left_seat.lower().replace("_", "")
        avatars.sort(key=lambda v: 0 if want in v[0].lower().replace("_", "") else 1)
    rigs = []
    for name, _x, path in avatars:
        rig = os.path.join(work, f"{name}_rig.blend")
        blender("-P", script("rig_roblox_avatar.py"), "--", path, rig, label=f"Rigging {name}")
        rigs.append(rig)
    merged = os.path.join(work, "couple_rigs.blend")
    blender(rigs[0], "-P", script("merge_rigs.py"), "--", rigs[1], merged,
            label=f"Seating {avatars[0][0]} (left) and {avatars[1][0]} (right)")
    return merged


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--obj", required=True, help="Studio 'Export Selection' .obj")
    ap.add_argument("--obj2", help="couple mode: second avatar's .obj, if exported separately")
    ap.add_argument("--couple", action="store_true", help="two avatars on the double swing, holding hands")
    ap.add_argument("--left-seat", help="couple mode: name of the avatar who sits on the left seat")
    ap.add_argument("--name", required=True, help="name for the output folder and files")
    ap.add_argument("--render", choices=("none", "preview", "720", "1080", "full"), default="none")
    a = ap.parse_args()
    if a.obj2:
        a.couple = True
    if a.render == "full":
        a.render = "1080"

    out = os.path.join(PROJECT, "avatars", a.name)
    work = os.path.join(out, "work")
    os.makedirs(work, exist_ok=True)
    scene = os.path.join(work, "swing_scene.blend")
    detailed = os.path.join(work, "swing_scene_detailed.blend")
    ocean = os.path.join(work, "swing_scene_ocean.blend")
    video = os.path.join(out, "swing_video.blend")
    final = os.path.join(out, f"Island Swing - {a.name}.blend")

    if a.couple:
        rigged = rig_couple(a, work)
    else:
        rigged = os.path.join(work, f"{a.name}_rig.blend")
        blender("-P", script("rig_roblox_avatar.py"), "--", existing(a.obj), rigged, label="Rigging the avatar")
    blender(rigged, "-P", script("build_swing_scene.py"), "--", scene, label="Seating on the swing")
    blender(scene, "-P", script("detail_tree_swing.py"), "--", detailed, label="Island, tree, ice cream")
    blender(detailed, "-P", script("ocean_upgrade.py"), "--", ocean, label="Ocean and background")
    blender(ocean, "-P", script("make_video.py"), "--", video, label="Cameras and cuts")
    blender(video, "--python-expr",
            "import bpy; bpy.ops.file.pack_all(); bpy.context.scene.frame_set(1); "
            f"bpy.ops.wm.save_as_mainfile(filepath=r'{final}', compress=True)",
            label="Saving the project file")
    os.remove(video)
    shutil.rmtree(work, ignore_errors=True)
    print("Project:", final)

    if a.render == "none":
        return
    if not os.path.isfile(MUSIC):
        blender("--python", script("make_music.py"), "--", MUSIC, label="Composing the music")
    mode = {"preview": "40", "720": "720", "1080": "1080"}[a.render]
    frames = os.path.join(out, "renders", "frames")
    blender(final, "-P", script("render_video.py"), "--", mode, frames, label=f"Rendering 480 frames ({a.render})")
    mp4 = os.path.join(out, "renders", f"{a.name}_island_swing_{a.render}.mp4")
    blender("--python", script("assemble_video.py"), "--", frames, MUSIC, mp4, label="Adding the music")
    shutil.rmtree(frames, ignore_errors=True)
    print("Video:", mp4)


if __name__ == "__main__":
    main()
