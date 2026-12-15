"""Sound: music (aligned to a beat, looped, ducked under big moments), recorded hit / whoosh /
footstep samples per event, slow-mo vwooms, footsteps from the feet, and project cues."""
import math
import os
import random
import wave

import bpy
import numpy as np
from mathutils import Quaternion, Vector

from .core import clamp, copy_pose, smooth
from types import SimpleNamespace


def run(pr):
    G, P = pr.order
    events, TOP, N, FPS, scene = pr.events, pr.top, pr.N, pr.fps, pr.scene
    Fm, N_OUT, SLOWMO = pr.Fm, pr.N_OUT, pr.slowmo
    # ================================================================ SOUND
    SR = 44100
    nrng = np.random.default_rng(5)


    def tt(sec):
        return np.arange(int(SR * sec)) / SR


    def thump(f0, dec, sec=0.4):
        t = tt(sec)
        return np.sin(2 * np.pi * np.cumsum(f0 + f0 * 1.5 * np.exp(-t * 40)) / SR) * np.exp(-t * dec)


    def noise_burst(sec, dec, hp=True):
        n = nrng.normal(size=int(SR * sec))
        if hp:
            n = np.diff(np.concatenate([[0], n]))
        return n * np.exp(-tt(sec) * dec)


    def whoosh(sec=0.22, k=25):
        n = nrng.normal(size=int(SR * sec))
        n = np.convolve(n, np.ones(k) / k, "same")
        return n * np.sin(np.linspace(0, np.pi, len(n))) ** 2


    def ringing(f, sec, dec):
        t = tt(sec)
        return (np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 2.76 * t)) * np.exp(-t * dec)


    def layer(*parts):
        n = max(len(x) for x, _ in parts)
        out = np.zeros(n)
        for x, g in parts:
            out[: len(x)] += x * g
        return out


    SFXDIR = pr.path("sfx")
    _LIB = {}


    def samp(prefix, rate=1.0):
        """A random take of a recorded sound (CC0 packs in fight/sfx), optionally pitched by `rate`."""
        names = sorted(f_[:-4] for f_ in os.listdir(SFXDIR) if f_.startswith(prefix) and f_.endswith(".wav"))
        name = names[int(nrng.integers(len(names)))]
        if name not in _LIB:
            with wave.open(os.path.join(SFXDIR, name + ".wav")) as w_:
                x = np.frombuffer(w_.readframes(w_.getnframes()), dtype="<i2").astype(np.float32) / 32768
                if w_.getnchannels() == 2:
                    x = x.reshape(-1, 2).mean(1)
            _LIB[name] = x / (np.abs(x).max() + 1e-6)
        x = _LIB[name]
        rate *= float(nrng.uniform(0.96, 1.04))
        return np.interp(np.arange(0, len(x) - 1, rate), np.arange(len(x)), x)


    def rise(sec=0.7):
        n = nrng.normal(size=int(SR * sec))
        n = np.convolve(n, np.ones(40) / 40, "same")
        return n * np.linspace(0, 1, len(n)) ** 2


    def clang(rate=1.0):
        """Steel on steel: bright inharmonic ringing over a sharp hit (synthesized; no metal samples yet)."""
        return layer((ringing(1480 * rate, 1.1, 5.5), 0.45), (ringing(2330 * rate, 0.8, 8), 0.3),
                     (ringing(3710 * rate, 0.5, 13), 0.2), (noise_burst(0.06, 70), 0.6),
                     (samp("impactPlank_medium", 1.6 * rate), 0.35))

    def steel(rate=1.0):
        """A recorded sword clash (fight/sfx/swordclash_*.wav), trimmed so the hit lands on the contact frame."""
        return samp("swordclash", rate * float(nrng.uniform(0.94, 1.06)))[int(0.045 * SR):]

    CLASH_GAIN = float(pr.cfg.get("clash_gain", 0.6))
    SFX = {
        # blade on blade: the recorded clash is saved for the clashes that matter; quick rally blocks rotate
        "bladeclash": lambda: layer((steel(1.0), 1.0), (thump(70, 10, 0.4), 0.2)),
        "bladeclash_heavy": lambda: layer((steel(0.86), 1.0), (steel(1.0), 0.35), (thump(55, 6, 0.8), 0.45)),
        "ting_a": lambda: layer((clang(1.0), 1.0), (clang(0.83), 0.6), (thump(70, 10, 0.4), 0.3)),
        "ting_b": lambda: layer((clang(1.14), 0.9), (clang(0.92), 0.45), (noise_burst(0.04, 90), 0.4)),
        "ting_rec": lambda: steel(1.22)[: int(0.35 * SR)] * np.linspace(1, 0, int(0.35 * SR)) ** 1.5 * 0.7,
        "face": lambda: layer((samp("impactPunch_medium"), 1.0), (thump(90, 14), 0.35)),
        "body": lambda: layer((samp("impactSoft_heavy"), 1.0), (samp("impactPunch_medium", 0.85), 0.45), (thump(60, 10, 0.5), 0.4)),
        "block": lambda: layer((samp("impactSoft_medium", 1.1), 0.8), (samp("impactPlank_medium", 1.2), 0.25)),
        "bigblock": lambda: layer((samp("impactSoft_heavy", 0.9), 1.0), (samp("impactPlank_medium", 0.9), 0.4), (thump(100, 12, 0.4), 0.5)),
        "big": lambda: layer((samp("impactPunch_heavy"), 1.1), (samp("impactSoft_heavy", 0.85), 0.6), (thump(55, 7, 0.7), 0.6)),
        "launch": lambda: layer((samp("impactPunch_heavy", 0.85), 1.2), (samp("impactSoft_heavy", 0.8), 0.7), (thump(50, 6, 0.8), 0.8)),
        "clash": lambda: layer((samp("impactPunch_heavy", 0.8), 1.2), (samp("impactPunch_heavy", 0.7), 0.8), (thump(46, 4, 1.1), 0.9), (ringing(620, 0.9, 5), 0.2)),
        "ko": lambda: layer((samp("impactPunch_heavy", 0.72), 1.4), (samp("impactSoft_heavy", 0.7), 0.9), (thump(42, 3.5, 1.3), 1.0), (ringing(410, 1.2, 4), 0.15)),
        "land": lambda: layer((samp("impactWood_heavy", 0.85), 1.0), (samp("impactSoft_heavy", 0.8), 0.8), (thump(42, 6, 0.8), 0.6)),
        "throwland": lambda: layer((samp("impactWood_heavy", 0.85), 1.0), (samp("impactSoft_heavy", 0.8), 0.8), (thump(42, 6, 0.8), 0.6)),
        "land2": lambda: layer((samp("impactWood_heavy"), 0.6), (samp("impactSoft_medium"), 0.5)),
        "stomp": lambda: layer((samp("footstep_wood", 0.85), 0.9), (thump(70, 14, 0.3), 0.3)),
        "slam": lambda: layer((samp("impactWood_heavy", 0.7), 1.3), (samp("impactPunch_heavy", 0.75), 1.0), (thump(38, 3, 1.2), 1.1), (noise_burst(0.3, 12, hp=False), 0.4)),
        "shove": lambda: layer((samp("impactSoft_heavy", 0.9), 1.0), (samp("impactPunch_medium", 0.8), 0.5)),
        "power": lambda: layer((thump(40, 2.5, 1.5), 1.0), (noise_burst(0.5, 6, hp=False), 0.5)),
    }
    _OLD_SFX = {
        "face": lambda: layer((thump(95, 14), 0.9), (noise_burst(0.12, 45), 0.6)),
        "body": lambda: layer((thump(60, 10, 0.5), 1.0), (noise_burst(0.1, 50, hp=False), 0.4)),
        "block": lambda: layer((thump(140, 22, 0.25), 0.55), (noise_burst(0.06, 70), 0.35)),
        "bigblock": lambda: layer((thump(110, 12, 0.4), 0.9), (noise_burst(0.12, 40), 0.5)),
        "big": lambda: layer((thump(55, 7, 0.7), 1.2), (noise_burst(0.16, 30), 0.7)),
        "launch": lambda: layer((thump(52, 6, 0.8), 1.3), (noise_burst(0.18, 26), 0.7)),
        "clash": lambda: layer((thump(48, 4, 1.1), 1.3), (noise_burst(0.25, 18), 0.8), (ringing(620, 0.9, 5), 0.25)),
        "ko": lambda: layer((thump(44, 3.5, 1.3), 1.5), (noise_burst(0.3, 14), 0.9), (ringing(410, 1.2, 4), 0.2)),
        "land": lambda: layer((thump(42, 6, 0.8), 1.1), (noise_burst(0.3, 14, hp=False), 0.5)),
        "land2": lambda: layer((thump(46, 8, 0.5), 0.7), (noise_burst(0.2, 18, hp=False), 0.3)),
        "stomp": lambda: layer((thump(70, 14, 0.3), 0.6), (noise_burst(0.08, 40, hp=False), 0.2)),
    }
    with wave.open(pr.path(pr.cfg["music"]["file"])) as w:
        m_sr, m_ch = w.getframerate(), w.getnchannels()
        music = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, m_ch).astype(np.float32) / 32768
    if m_ch == 1:
        music = np.repeat(music, 2, axis=1)
    if m_sr != SR:              # a 48 kHz track played as 44.1 kHz runs 8% slow and flat: convert it first
        n_new = int(len(music) * SR / m_sr)
        src = np.arange(n_new, dtype=np.float64) * (m_sr / SR)
        music = np.stack([np.interp(src, np.arange(len(music)), music[:, c]) for c in range(2)], 1).astype(np.float32)
        print(f"music resampled {m_sr} -> {SR} Hz")
    BAR = 4 * 60 / pr.cfg["music"]["bpm"]                       # the loop starts on a downbeat
    segs = pr.cfg["music"].get("segments")
    if segs:                    # play these (start, end) seconds of the track back to back, crossfaded, from frame 1
        xf = int(0.04 * SR)
        out = music[int(segs[0][0] * SR):int(segs[0][1] * SR)]
        for s0, s1 in segs[1:]:
            nxt = music[int(s0 * SR) - xf:int(s1 * SR)]
            ramp = np.linspace(0, 1, xf, dtype=np.float32)[:, None]
            out[-xf:] = out[-xf:] * (1 - ramp) + nxt[:xf] * ramp
            out = np.concatenate([out, nxt[xf:]])
        music = out
        print("music segments", segs)
    else:
        _off = (-(Fm(pr.music_align) - 1) / FPS) % BAR if pr.music_align else 0.0   # this frame lands on bar 1
        music = music[int(_off * SR):]
        print("music offset %.2f s" % _off)
    n_total = int(SR * N_OUT / FPS)
    mix = np.zeros((n_total, 2), dtype=np.float32)
    if len(music) < n_total:                                    # loop the track (with a crossfade) if the fight outlasts it
        xf = int(SR * 0.5)
        lp = int(SR * 8 * 60 / 128)
        while len(music) < n_total:
            tail = music[-lp:].copy()
            fade_in = np.linspace(0, 1, xf)[:, None]
            music[-xf:] = music[-xf:] * (1 - fade_in) + tail[:xf] * fade_in
            music = np.concatenate([music, tail[xf:]])
    m_len = min(n_total, len(music))
    mix[:m_len] += music[:m_len] * 0.8
    # the music ducks under the big moments and fades at the end
    env = np.ones(n_total, dtype=np.float32)
    for e in events:
        if e["kind"] in ("clash", "ko", "launch") or (e["kind"] == "bladeclash" and e["power"] >= 1.8):
            i0 = int((Fm(e["frame"]) - 1) / FPS * SR)
            ln = int((e["hs"] + 10) / FPS * SR)
            env[i0:i0 + ln] *= 0.35
    for hit in SLOWMO:                                          # the music sinks while time slows down
        i0 = int((Fm(hit - 22) - 1) / FPS * SR)
        i1 = int((Fm(hit) - 1) / FPS * SR)
        env[i0:i1] *= 0.5
    for f0, f1, lvl in getattr(pr, "hush", []):                 # pr.hush: near-silence before a big moment
        i0 = max(0, int((Fm(f0) - 1) / FPS * SR))
        i1 = min(n_total, int((Fm(f1) - 1) / FPS * SR))
        r0, r1 = int(SR * 0.45), int(SR * 0.6)                  # sink over 0.45 s, swell back over 0.6 s
        seg = np.ones(n_total, dtype=np.float32)
        seg[i0:i1] = lvl
        a_ = max(0, i0 - r0)
        seg[a_:i0] = np.linspace(1, lvl, i0 - a_)
        b_ = min(n_total, i1 + r1)
        seg[i1:b_] = np.linspace(lvl, 1, b_ - i1)
        env *= seg
    fade = int(SR * 2.5)
    m_end = min(n_total, len(music))
    env[m_end - fade:m_end] *= np.linspace(1, 0, fade) ** 1.5
    env[m_end:] = 0.0
    k = np.ones(600) / 600
    env = np.convolve(env, k, "same")
    mix *= env[:, None]


    def put(sig, sec, gain, pan=0.0):
        i = int(sec * SR)
        if i >= n_total or i < 0:
            return
        sig = sig[: n_total - i] * gain
        mix[i:i + len(sig), 0] += sig * math.cos((pan + 1) * math.pi / 4)
        mix[i:i + len(sig), 1] += sig * math.sin((pan + 1) * math.pi / 4)


    for hit in SLOWMO:                                          # a deep "vwoom" as time slows
        put(samp("swish", 0.4), (Fm(hit - 26) - 1) / FPS, 0.32, 0.0)
    last_ting, ting_count = [None], {}
    for e in events:
        sec = (Fm(e["frame"]) - 1) / FPS
        pan = pr.pan[e["attacker"]]
        k = e["kind"]
        if k == "slowmiss":
            put(samp("swish", 0.5), sec - 0.4, 0.55, pan)
        elif k == "power":
            put(rise(0.7), (Fm(e["frame"] - 42) - 1) / FPS, 0.35, pan)
        elif k not in ("land", "land2", "stomp", "throwland"):
            put(samp("swish", 0.85 if "spin" in e["tags"] or k in ("launch", "ko", "slam") else 1.05),
                (Fm(e["frame"] - 10) - 1) / FPS, 0.4 if k == "miss" else 0.28, pan)
        if "spin" in e["tags"]:
            put(samp("swish", 0.7), (Fm(e["frame"] - 18) - 1) / FPS, 0.3, pan)
        if k in SFX:
            gain = CLASH_GAIN if k == "bladeclash" else 0.6               # steel clangs sit under the music
            kk = k
            if k == "bladeclash":
                if e["power"] >= 1.8:
                    kk = "bladeclash_heavy"                                   # binds, huge blocks: the full clash, low
                elif e["power"] < 1.3:                                        # rally blocks: rotate, never twice running
                    pool = [x for x in ("ting_a", "ting_b", "ting_rec") if x != last_ting[0]]
                    w_ = np.array([{"ting_a": 0.45, "ting_b": 0.35, "ting_rec": 0.2}[x] for x in pool])
                    kk = pool[int(nrng.choice(len(pool), p=w_ / w_.sum()))]
                    last_ting[0] = kk
                ting_count[kk] = ting_count.get(kk, 0) + 1
            put(SFX[kk](), sec, gain, pan if k not in ("clash", "slam", "power") else 0.0)
    print("blade clash sounds:", dict(sorted(ting_count.items())))
    # footsteps whenever a foot comes back down onto the canvas
    for f, pan in ((G, pr.pan[G.tag]), (P, pr.pan[P.tag])):
        for side_ in ("footL", "footR"):
            last, up = -99, False
            for fr in range(2, N + 1):
                z_ = f.rec[side_][fr].z - TOP
                if z_ > 0.07:
                    up = True
                elif up and z_ < 0.025:
                    up = False
                    if fr - last > 6:
                        put(samp("footstep_wood", 1.1), (Fm(fr) - 1) / FPS, 0.12, pan)
                        last = fr
    snd = SimpleNamespace(pr=pr, mix=mix, put=put, samp=samp, SR=SR, n_total=n_total, Fm=Fm, FPS=FPS,
                          N=N, N_OUT=N_OUT, SFXDIR=SFXDIR, scene=scene)
    for cue in pr.sound_cues:                                   # project-specific sounds (bells, z-z-z...)
        cue(snd)
    peak = np.abs(mix).max()
    if peak > 0.95:
        mix *= 0.95 / peak
    with wave.open(pr.out_wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((mix * 32767).astype("<i2").tobytes())
    print("audio:", pr.out_wav)
