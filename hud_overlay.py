"""Battlegrounds-style HUD for the keyed fight: health bars + name tags, drawn as transparent PNGs per frame.

py -I hud_overlay.py fight_keyed_hud.json fight_keyed_heads.json OUT_DIR WIDTH HEIGHT
Then composite over the rendered frames with ffmpeg's overlay filter (see mux in the HOW TO / session notes).
"""
import json
import math
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFont

HUD, HEADS, OUT, W, H = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
os.makedirs(OUT, exist_ok=True)
hud = json.load(open(HUD))
heads = json.load(open(HEADS))["heads"]
N = hud["n_out"]
u = H / 720.0
FONT_DIR = "C:/Windows/Fonts"
F_NAME = ImageFont.truetype(os.path.join(FONT_DIR, "seguibl.ttf"), max(8, int(26 * u)))
F_NUM = ImageFont.truetype(os.path.join(FONT_DIR, "segoeuib.ttf"), max(7, int(17 * u)))
F_KO = ImageFont.truetype(os.path.join(FONT_DIR, "seguibl.ttf"), max(7, int(19 * u)))

NAMES = {"G": "fighter_a", "P": "fighter_c"}
TINT = {"G": (255, 150, 60), "P": (176, 96, 255)}
OTHER = {"G": "P", "P": "G"}

# ---------------------------------------------------------------- damage model
BASE = {"face": 5, "body": 5, "big": 9, "launch": 12, "slam": 12, "throwland": 10, "shove": 6,
        "block": 1, "bigblock": 2, "clash": 3}
ev = hud["events"]
ko_f = hud["ko"]


def simulate(sg, sp):
    hp = {"G": 100.0, "P": 100.0}
    hits = []                                   # (frame, victim, damage) ; heal = negative damage
    for e in ev:
        k, by, f = e["kind"], e["by"], e["f"]
        if k == "power":
            hits.append((f, by, -30.0))
            continue
        if k == "ko":
            hits.append((f, OTHER[by], 999.0))
            continue
        if k not in BASE:
            continue
        dmg = BASE[k] * (e["power"] if k in ("face", "body", "big") else 1.0)
        if k == "clash":
            hits.append((f, "G", dmg * sg))
            hits.append((f, "P", dmg * sp))
            continue
        v = OTHER[by]
        hits.append((f, v, dmg * (sg if v == "G" else sp)))
    hits.sort()
    low = {"G": 100.0, "P": 100.0}
    before_ko = None
    for f, v, d in hits:
        if d >= 999:
            before_ko = hp["P"]
        hp[v] = max(0.0, min(100.0, hp[v] - d))
        if f < ko_f:
            low[v] = min(low[v], hp[v])
    return hits, hp, before_ko, low


# scale each fighter's damage taken: Kindred ends near 30 HP, fighter_c is on ~16 when the finisher lands
sg = sp = 1.0
for _ in range(60):
    hits, hp, bko, low = simulate(sg, sp)
    sg *= 1 + 0.15 * ((hp["G"] - 30) / 100)
    sp *= 1 + 0.15 * (((bko or 0) - 16) / 100)
hits, hp, bko, low = simulate(sg, sp)
print("damage scale G %.2f P %.2f | Kindred ends %.0f, fighter_c before KO %.0f, lowest before KO %s"
      % (sg, sp, hp["G"], bko, {k: round(v) for k, v in low.items()}))

# per-frame HP, the trailing white "chip" bar, and hit flashes / shakes
hpv = {"G": [100.0] * (N + 2), "P": [100.0] * (N + 2)}
chip = {"G": [100.0] * (N + 2), "P": [100.0] * (N + 2)}
flash = {"G": [0.0] * (N + 2), "P": [0.0] * (N + 2)}
shake = {"G": [0.0] * (N + 2), "P": [0.0] * (N + 2)}
heal = {"G": [0.0] * (N + 2), "P": [0.0] * (N + 2)}
cur = {"G": 100.0, "P": 100.0}
by_frame = {}
for f, v, d in hits:
    by_frame.setdefault(f, []).append((v, d))
last_hit = {"G": -99, "P": -99}
for t in range(1, N + 2):
    for v, d in by_frame.get(t, []):
        cur[v] = max(0.0, min(100.0, cur[v] - d))
        if d > 0:
            last_hit[v] = t
            for k in range(10):
                if t + k <= N + 1:
                    flash[v][t + k] = max(flash[v][t + k], (1 - k / 10) ** 2)
                    shake[v][t + k] = max(shake[v][t + k], min(1.0, d / 14) * (1 - k / 10))
        else:
            for k in range(30):
                if t + k <= N + 1:
                    heal[v][t + k] = max(heal[v][t + k], 1 - k / 30)
    for v in "GP":
        hpv[v][t] = cur[v]
        c = chip[v][t - 1]
        if c < cur[v]:
            c = cur[v]                                  # healing: the chip follows straight up
        elif t - last_hit[v] > 20:
            c = max(cur[v], c - 0.9)                     # the white chunk drains after a beat
        chip[v][t] = c
shown = {v: list(hpv[v]) for v in "GP"}                  # the green bar eases to its value over a few frames
for v in "GP":
    for t in range(2, N + 2):
        a = shown[v][t - 1]
        b = hpv[v][t]
        shown[v][t] = b if b > a else a + (b - a) * 0.55


def bar_col(frac):
    if frac > 0.5:
        return (80, 230, 110)
    if frac > 0.25:
        return (250, 205, 60)
    return (240, 70, 60)


def mix(c1, c2, a):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * a) for i in range(3))


rng = random.Random(4)
BW, BH = int(470 * u), int(24 * u)
MX, MY = int(26 * u), int(52 * u)


def panel(dr, who, t, slide):
    right = who == "P"
    sx = rng.uniform(-1, 1) * 7 * u * shake[who][t]
    sy = rng.uniform(-1, 1) * 5 * u * shake[who][t]
    x0 = (W - MX - BW if right else MX) + sx
    y0 = MY + sy - slide
    hpn = shown[who][t] / 100
    ch = chip[who][t] / 100
    tint = TINT[who]
    # name tag above the bar
    name = NAMES[who]
    tw = dr.textlength(name, font=F_NAME)
    nx = x0 + BW - tw if right else x0
    ny = y0 - 34 * u
    dr.text((nx, ny), name, font=F_NAME, fill=(255, 255, 255, 255), stroke_width=max(1, int(3 * u)),
            stroke_fill=(0, 0, 0, 230))
    # accent stripe in the fighter's colour
    sxw = int(8 * u)
    ax = x0 + BW + int(6 * u) if right else x0 - sxw - int(6 * u)
    dr.rounded_rectangle([ax, y0, ax + sxw, y0 + BH], radius=int(3 * u), fill=(*tint, 255))
    # frame + backing
    pad = max(1, int(3 * u))
    dr.rounded_rectangle([x0 - pad, y0 - pad, x0 + BW + pad, y0 + BH + pad], radius=int(6 * u), fill=(10, 10, 14, 215),
                         outline=(255, 255, 255, 70), width=max(1, int(1.5 * u)))
    # chip (white) then the health itself
    def seg(frac, col):
        if frac <= 0.002:
            return
        w = BW * frac
        box = [x0 + BW - w, y0, x0 + BW, y0 + BH] if right else [x0, y0, x0 + w, y0 + BH]
        dr.rounded_rectangle(box, radius=int(4 * u), fill=col)
    seg(ch, (255, 255, 255, 210))
    col = bar_col(hpn)
    col = mix(col, (255, 255, 255), flash[who][t] * 0.85)
    col = mix(col, (180, 255, 190), heal[who][t] * 0.7)
    seg(hpn, (*col, 255))
    # glossy top half
    if hpn > 0.002:
        w = BW * hpn
        box = [x0 + BW - w, y0, x0 + BW, y0 + BH * 0.42] if right else [x0, y0, x0 + w, y0 + BH * 0.42]
        dr.rounded_rectangle(box, radius=int(4 * u), fill=(255, 255, 255, 45))
    # number
    val = int(math.ceil(hpv[who][t]))
    txt = f"{val}" if val > 0 else "K.O."
    fnt = F_NUM if val > 0 else F_KO
    tw2 = dr.textlength(txt, font=fnt)
    tx = x0 + int(10 * u) if right else x0 + BW - tw2 - int(10 * u)
    dr.text((tx, y0 + BH / 2), txt, font=fnt, anchor="lm", fill=(255, 255, 255, 255) if val > 0 else (255, 80, 70, 255),
            stroke_width=max(1, int(2 * u)), stroke_fill=(0, 0, 0, 220))


def tag_geom(who, t, alpha_all):
    i = 0 if who == "G" else 1
    x, y, z, dist, stud = heads[min(t, len(heads)) - 1][i]
    if z <= 0.2 or alpha_all <= 0:
        return None
    # fade out in close-ups (tags would be huge) and at the frame edges
    a = alpha_all * max(0.0, min(1.0, (0.16 - stud) / 0.05))
    a *= max(0.0, min(1.0, x / 0.06, (1 - x) / 0.06, (1 - y) / 0.1 + 0.4))
    if a <= 0.02:
        return None
    size = max(10 * u, min(24 * u, stud * H * 0.42))
    py = (1 - y) * H - (1.1 if who == "G" else 0.75) * stud * H      # clear of Kindred's hat
    return dict(who=who, px=x * W, py=py, size=size, a=a, dist=dist)


def overhead(dr, g):
    who, px, py, size, a = g["who"], g["px"], g["py"], g["size"], g["a"]
    fnt = ImageFont.truetype(os.path.join(FONT_DIR, "seguibl.ttf"), max(7, int(size)))
    A = int(255 * a)
    dr.text((px, py), NAMES[who], font=fnt, anchor="ms", fill=(255, 255, 255, A),
            stroke_width=max(1, int(size * 0.12)), stroke_fill=(0, 0, 0, int(200 * a)))
    bw, bh = size * 4.2, max(3, size * 0.28)
    frac = shown[who][t] / 100
    by = py + size * 0.25
    dr.rectangle([px - bw / 2, by, px + bw / 2, by + bh], fill=(20, 20, 20, int(190 * a)))
    if frac > 0.002:
        dr.rectangle([px - bw / 2, by, px - bw / 2 + bw * frac, by + bh], fill=(*bar_col(frac), A))


def place_tags(t, alpha_all):
    """Both tags; if they would overlap, the farther fighter's tag stacks above the nearer one's."""
    gs = [g for g in (tag_geom("G", t, alpha_all), tag_geom("P", t, alpha_all)) if g]
    if len(gs) == 2:
        near, far = sorted(gs, key=lambda g: g["dist"])
        wn, wf = near["size"] * 7.6, far["size"] * 7.6
        need = (near["size"] + far["size"]) * 0.95
        if abs(near["px"] - far["px"]) < (wn + wf) / 2 and abs(near["py"] - far["py"]) < need:
            far["lift"] = far["py"] - min(far["py"], near["py"] - need)
    return gs


# lifts, smoothed over time so a stacked tag glides instead of jumping
_lift = {"G": [0.0] * (N + 2), "P": [0.0] * (N + 2)}
for t in range(1, N + 1):
    k = max(0.0, min(1.0, (t - 10) / 24))
    ta = max(0.0, min(1.0, (t - 20) / 20)) * max(0.0, min(1.0, 1 - (t - (ko_f + 40)) / 24))
    if k > 0:
        for g in place_tags(t, ta):
            _lift[g["who"]][t] = g.get("lift", 0.0)
LIFT = {}
for who in "GP":
    mx = [max(_lift[who][max(0, t - 6):t + 7]) for t in range(N + 2)]
    LIFT[who] = [sum(mx[max(0, t - 5):t + 6]) / len(mx[max(0, t - 5):t + 6]) for t in range(N + 2)]


start_in = 10                                     # the HUD drops in during the first moments
dance0 = hud["dance"][0]
for t in range(1, N + 1):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    k = max(0.0, min(1.0, (t - start_in) / 24))
    slide = (1 - (1 - (1 - k) ** 3)) * 120 * u if k < 1 else 0
    slide = (1 - k) ** 2 * 130 * u
    tag_a = max(0.0, min(1.0, (t - start_in - 10) / 20))
    tag_a *= max(0.0, min(1.0, 1 - (t - (ko_f + 40)) / 24))       # tags bow out after the knockout
    if k > 0:
        for g in place_tags(t, tag_a):
            g["py"] = g["py"] - LIFT[g["who"]][t]
            overhead(dr, g)
        for who in "GP":
            panel(dr, who, t, slide)
    img.save(os.path.join(OUT, f"h_{t:04d}.png"), compress_level=1)
print("HUD frames:", N, "->", OUT)
