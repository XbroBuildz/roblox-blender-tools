"""Draw stick figures from prop_check.py's dump: side view (top row) and view from above (bottom row).
py -I stick_sheet.py dump.json out.png"""
import json, sys
from PIL import Image, ImageDraw
d = json.load(open(sys.argv[1]))
segs, top = d["segs"], d["top"]
frames = sorted(segs, key=int)
W, H, S = 300, 300, 26                      # cell size, pixels per stud
img = Image.new("RGB", (W * len(frames), H * 2), (20, 22, 26))
dr = ImageDraw.Draw(img)
rigs = sorted({s[0] for f in frames for s in segs[f] if not s[0].startswith("prop:")})
col = {rigs[0]: (255, 160, 80), rigs[-1]: (180, 120, 255)}
def frame_axes(sg):
    """Centre each cell between the two fighters and look across the line joining them."""
    cen = {}
    for name, a, b in sg:
        if not name.startswith("prop:"):
            c = cen.setdefault(name, [0.0, 0.0, 0])
            c[0] += a[0] + b[0]
            c[1] += a[1] + b[1]
            c[2] += 2
    pts = [(c[0] / c[2], c[1] / c[2]) for c in cen.values()]
    mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    if len(pts) >= 2:
        dx, dy = pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]
    else:
        dx, dy = 1.0, 0.0
    n = (dx * dx + dy * dy) ** 0.5 or 1.0
    return mx, my, dx / n, dy / n


for i, f in enumerate(frames):
    ox = i * W + W // 2
    mx, my, ax, ay = frame_axes(segs[f])
    proj = lambda q: ((q[0] - mx) * ax + (q[1] - my) * ay, -(q[0] - mx) * ay + (q[1] - my) * ax, q[2])
    dr.text((i * W + 6, 4), "frame " + f, fill=(230, 230, 230))
    dr.line([(i * W, 0), (i * W, 2 * H)], fill=(60, 60, 60))
    gy = H - 30                                                  # canvas line in the side view
    dr.line([(i * W, gy), (i * W + W, gy)], fill=(90, 90, 90))
    for name, a, b in segs[f]:
        if name.startswith("prop:"):
            c, w = ((255, 230, 120) if "Katana" in name else (150, 230, 255)), 3
        else:
            c, w = col[name], 2
        a, b = proj(a), proj(b)
        # side view: along the line between the fighters, z up
        dr.line([(ox + a[0] * S, gy - (a[2] - top) * S), (ox + b[0] * S, gy - (b[2] - top) * S)], fill=c, width=w)
        # top view: from above, same axis
        cy = H + H // 2
        dr.line([(ox + a[0] * S, cy - a[1] * S), (ox + b[0] * S, cy - b[1] * S)], fill=c, width=w)
img.save(sys.argv[2])
print("sheet", sys.argv[2], img.size)
