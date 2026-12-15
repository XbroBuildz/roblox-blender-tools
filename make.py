"""
One command per step for an animkit project (a folder in BlenderRig/projects/ with project.json + choreo.py).

    py make.py build fight_v2           build the scene (.blend + audio + HUD data). No rendering.
    py make.py check fight_v2           rebuild-safety check: compare the build with the project's saved baseline
    py make.py baseline fight_v2        save the current build as the baseline
    py make.py draft fight_v2 [pct]     build if stale, render a fast low-res draft, add HUD + audio -> mp4
    py make.py final fight_v2           build if stale, render the full-quality 720p60 video -> mp4
    py make.py mux fight_v2 draft|final re-do only the HUD + audio + encode step on already-rendered frames

Renders are resumable: frames already on disk are kept, so an interrupted final picks up where it stopped.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))           # BlenderRig
ROOT = os.path.dirname(HERE)                                # the "Roblox Avatar Export" folder
BLENDER = r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"
TMP = tempfile.gettempdir()


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    hits = glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages",
                                  "Gyan.FFmpeg*", "*", "bin", "ffmpeg.exe"))
    if not hits:
        sys.exit("ffmpeg not found")
    return sorted(hits)[-1]


def load(name):
    pdir = os.path.join(HERE, "projects", name)
    cfg = json.load(open(os.path.join(pdir, "project.json"), encoding="utf-8"))
    p = lambda k: os.path.join(ROOT, cfg[k])                # noqa: E731
    paths = dict(dir=pdir, set=p("set"), blend=p("out_blend"), wav=p("out_wav"), renders=p("renders"))
    stem = os.path.splitext(paths["blend"])[0]
    paths.update(hud=stem + "_hud.json", heads=stem + "_heads.json")
    if "baseline" in cfg:
        paths["baseline"] = p("baseline")
    return cfg, paths


def blender(*args, log=None):
    cmd = [BLENDER, "-b", *args]
    print(">", " ".join(os.path.basename(a) if os.path.isabs(a) else a for a in cmd[1:]))
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    out = r.stdout + r.stderr
    if log:
        open(log, "w", encoding="utf-8").write(out)
    keep = [l for l in out.splitlines() if not any(s in l for s in ("boto3", "LZ4", "lz4", "rokoko", "Rokoko"))]
    if r.returncode:
        print("\n".join(keep[-40:]))
        sys.exit(f"blender failed ({r.returncode})")
    return keep


def stale(cfg, paths):
    """True if the build is missing or older than the choreography, the set, or any animkit code."""
    if not all(os.path.exists(paths[k]) for k in ("blend", "wav", "hud")):
        return True
    built = os.path.getmtime(paths["blend"])
    srcs = [paths["set"]] + glob.glob(os.path.join(paths["dir"], "*")) + \
        glob.glob(os.path.join(HERE, "animkit", "**", "*.py"), recursive=True)
    return any(os.path.getmtime(s) > built for s in srcs)


def build(name):
    cfg, paths = load(name)
    log = os.path.join(TMP, f"animkit_build_{name}.log")
    lines = blender(paths["set"], "--python-exit-code", "1", "-P", os.path.join(paths["dir"], "choreo.py"), "--",
                    paths["dir"], paths["blend"], paths["wav"], log=log)
    for l in lines:
        if l.startswith(("keyed fight", "separation", "effects:", "cameras:", "slow-mo", "audio:", "Saved")):
            print("  " + l)
    print("full log:", log)


def fingerprint(blend, out):
    blender(blend, "-P", os.path.join(HERE, "tools", "fingerprint.py"), "--", out)


def check(name):
    cfg, paths = load(name)
    if "baseline" not in paths:
        sys.exit("no baseline set in project.json")
    build(name)
    fp = os.path.join(TMP, f"animkit_check_{name}.npz")
    fingerprint(paths["blend"], fp)
    b = paths["baseline"]
    r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "tools", "compare_fingerprints.py"),
                        os.path.join(b, "fingerprint.npz"), fp, os.path.join(b, os.path.basename(paths["wav"])),
                        paths["wav"], os.path.join(b, os.path.basename(paths["hud"])), paths["hud"]])
    sys.exit(r.returncode)


def baseline(name):
    cfg, paths = load(name)
    b = paths.get("baseline") or sys.exit("no baseline set in project.json")
    os.makedirs(b, exist_ok=True)
    if stale(cfg, paths):
        build(name)
    fingerprint(paths["blend"], os.path.join(b, "fingerprint.npz"))
    for k in ("wav", "hud"):
        shutil.copy2(paths[k], b)
    print("baseline saved:", b)


def frames_dir(cfg, kind):
    return os.path.join(TMP, f"animkit_{cfg['video_name']}_{kind}")


def render(name, kind, pct=50):
    cfg, paths = load(name)
    if stale(cfg, paths):
        print("build is out of date: rebuilding first")
        build(name)
    out = frames_dir(cfg, kind)
    os.makedirs(out, exist_ok=True)
    script = "render_draft.py" if kind == "draft" else "render_final.py"
    args = [out] + ([str(pct)] if kind == "draft" else [])
    blender(paths["blend"], "-P", os.path.join(HERE, script), "--", *args,
            log=os.path.join(TMP, f"animkit_render_{name}_{kind}.log"))
    mux(name, kind, pct)


def mux(name, kind, pct=50):
    cfg, paths = load(name)
    frames = frames_dir(cfg, kind)
    if not os.path.exists(os.path.join(frames, "f_0001.jpg")):
        sys.exit("no rendered frames in " + frames)
    w, h = (1280 * pct // 100, 720 * pct // 100) if kind == "draft" else (1280, 720)
    use_hud = cfg.get("hud", True)
    # HUD: head positions from the built scene, then HP bars / name tags drawn per frame
    if use_hud and (not os.path.exists(paths["heads"]) or os.path.getmtime(paths["heads"]) < os.path.getmtime(paths["blend"])):
        blender(paths["blend"], "-P", os.path.join(HERE, "hud_track.py"), "--", paths["heads"])
    hud_dir = os.path.join(TMP, f"animkit_{cfg['video_name']}_hud_{w}x{h}")
    if use_hud:
        os.makedirs(hud_dir, exist_ok=True)
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "hud_overlay.py"), paths["hud"], paths["heads"],
                        hud_dir, str(w), str(h)], check=True)
    os.makedirs(paths["renders"], exist_ok=True)
    base = cfg["video_name"] + ("_DRAFT_%dp" % h if kind == "draft" else "_FINAL_720p60")
    out, i = os.path.join(paths["renders"], base + ".mp4"), 2
    while os.path.exists(out):                               # never overwrite an earlier video
        out, i = os.path.join(paths["renders"], f"{base}_{i}.mp4"), i + 1
    crf = "20" if kind == "draft" else "17"
    fps = str(cfg.get("fps", 60))
    if use_hud:
        inputs = ["-framerate", fps, "-start_number", "1", "-i", os.path.join(frames, "f_%04d.jpg"),
                  "-framerate", fps, "-start_number", "1", "-i", os.path.join(hud_dir, "h_%04d.png"), "-i", paths["wav"]]
        video = ["-filter_complex", "[0:v][1:v]overlay=0:0:format=auto,format=yuv420p[v]", "-map", "[v]", "-map", "2:a"]
    else:                                                    # "hud": false in project.json -> no HP bars / tags
        inputs = ["-framerate", fps, "-start_number", "1", "-i", os.path.join(frames, "f_%04d.jpg"), "-i", paths["wav"]]
        video = ["-vf", "format=yuv420p", "-map", "0:v", "-map", "1:a"]
    subprocess.run([find_ffmpeg(), "-y", "-loglevel", "error"] + inputs + video + ["-c:v", "libx264", "-preset", "slow", "-crf", crf, "-profile:v", "high",
                    "-movflags", "+faststart", "-c:a", "aac", "-b:a", "256k", "-shortest", out], check=True)
    if cfg.get("outro"):                                     # a clip glued on the end (sound and all), e.g. a meme cut
        clip = os.path.join(ROOT, cfg["outro"])
        tmp = out[:-4] + "_body.mp4"
        os.replace(out, tmp)
        fc = (f"[0:v]fps={fps},setsar=1,format=yuv420p[a];"
              f"[1:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,"
              f"fps={fps},setsar=1,format=yuv420p[b];"
              "[0:a]aresample=48000,aformat=channel_layouts=stereo[x];[1:a]aresample=48000,aformat=channel_layouts=stereo[y];"
              "[a][x][b][y]concat=n=2:v=1:a=1[v][o]")
        subprocess.run([find_ffmpeg(), "-y", "-loglevel", "error", "-i", tmp, "-i", clip, "-filter_complex", fc,
                        "-map", "[v]", "-map", "[o]", "-c:v", "libx264", "-preset", "slow", "-crf", crf,
                        "-profile:v", "high", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "256k", out], check=True)
        os.remove(tmp)
        print("  + outro:", cfg["outro"])
    print("video:", out, "(%.1f MB)" % (os.path.getsize(out) / 1e6))


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True, errors="replace")
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd, name = sys.argv[1], sys.argv[2]
    extra = sys.argv[3:]
    if cmd == "build":
        build(name)
    elif cmd == "check":
        check(name)
    elif cmd == "baseline":
        baseline(name)
    elif cmd in ("draft", "final"):
        render(name, cmd, int(extra[0]) if extra else 50)
    elif cmd == "mux":
        mux(name, extra[0] if extra else "draft")
    else:
        sys.exit(__doc__)
