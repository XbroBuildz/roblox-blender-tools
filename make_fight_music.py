"""
Original, copyright-free upbeat chiptune-funk track for the boxing fight.
128 BPM, 16 bars = 30 s: ring bell + soft count-in (bars 1-2), then one small steady loop to the end
(same pace and energy throughout, no build-ups or big ending; it just fades). Fight sounds go on top.

  blender -b --python make_fight_music.py -- <out.wav>      (uses Blender's bundled numpy)
Also writes <out>.beats.txt with the time of every beat (seconds), for syncing punches.
"""

import sys
import wave

import numpy as np

SR = 44100
BPM = 128
BEAT = 60 / BPM
BAR = BEAT * 4
BARS = 16
DUR = BAR * BARS
N = int(SR * DUR)
rng = np.random.default_rng(7)
L = np.zeros(N)
R = np.zeros(N)


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def put(sig, t, gain=1.0, pan=0.0):
    i = int(t * SR)
    if i >= N:
        return
    sig = sig[: N - i] * gain
    L[i:i + len(sig)] += sig * np.cos((pan + 1) * np.pi / 4)
    R[i:i + len(sig)] += sig * np.sin((pan + 1) * np.pi / 4)


def tt(sec):
    return np.arange(int(SR * sec)) / SR


def square(f, sec, duty=0.25):
    t = tt(sec)
    return np.where((t * f) % 1.0 < duty, 1.0, -1.0)


def env(sig, a=0.004, d=0.08, s=0.6, r=0.05):
    n = len(sig)
    t = np.arange(n) / SR
    e = np.minimum(t / a, 1.0) * (s + (1 - s) * np.exp(-t / d))
    rel = int(r * SR)
    if rel and n > rel:
        e[-rel:] *= np.linspace(1, 0, rel)
    return sig * e


def kick():
    t = tt(0.35)
    f = 50 + 120 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)


def snare():
    t = tt(0.22)
    noise = rng.normal(size=len(t))
    noise = np.convolve(noise, np.array([1, -0.9]), "same")
    return (noise * 0.6 + np.sin(2 * np.pi * 190 * t) * 0.5) * np.exp(-t * 18)


def hat(open_=False):
    t = tt(0.18 if open_ else 0.05)
    n = rng.normal(size=len(t))
    n = np.diff(np.concatenate([[0], n]))
    return n * np.exp(-t * (14 if open_ else 70))


def bell():
    t = tt(2.5)
    sig = sum(np.sin(2 * np.pi * 880 * k * t) * a for k, a in ((1, 1), (2.76, 0.5), (5.4, 0.25), (8.9, 0.1)))
    return sig * np.exp(-t * 1.6)


def hit():
    """Big KO impact: low boom + noise crack."""
    t = tt(1.2)
    boom = np.sin(2 * np.pi * np.cumsum(40 + 90 * np.exp(-t * 6)) / SR) * np.exp(-t * 3)
    crack = rng.normal(size=len(t)) * np.exp(-t * 25)
    return boom + crack * 0.6


# A minor fight progression: Am  F  C  G  (one chord per bar)
CHORDS = [(57, [57, 60, 64]), (53, [53, 57, 60]), (48, [52, 55, 60]), (55, [55, 59, 62])]
LEAD_RIFF = [0, None, 2, 0, None, 1, 2, None, 0, None, 2, 1, 0, None, 1, None]   # chord-tone index per 16th

# bars 1-2: bell + drum count-in
put(bell(), 0.0, 0.35)
put(bell(), BEAT * 1.0, 0.25)
for b in range(4):
    put(snare(), BAR + b * BEAT, 0.35 + b * 0.1)
for b in range(4):
    put(snare(), BAR + 2 * BEAT + b * BEAT / 2, 0.5)

# bars 3-14: the fight loop
for bar in range(2, 16):
    t0 = bar * BAR
    root, tones = CHORDS[(bar - 2) % 4]
    # drums
    for b in range(4):
        put(kick(), t0 + b * BEAT, 0.6 if b in (0, 2) else 0.35)
        if b in (1, 3):
            put(snare(), t0 + b * BEAT, 0.35)
        for s in range(2):
            put(hat(open_=(s == 1 and b == 3)), t0 + b * BEAT + s * BEAT / 2, 0.18, pan=0.3)
    # bouncing octave bass in 8ths
    for e in range(8):
        f = hz(root - 12 + (12 if e % 2 else 0))
        put(env(square(f, BEAT / 2 * 0.9, duty=0.5), d=0.06, s=0.3), t0 + e * BEAT / 2, 0.16)
    # chord stabs on the off-beats
    for b in (0.5, 1.5, 2.5, 3.5):
        stab = sum(square(hz(m + 12), 0.12, duty=0.125) for m in tones) / 3
        put(env(stab, d=0.04, s=0.0, r=0.02), t0 + b * BEAT, 0.08, pan=-0.3)
    # lead riff from bar 5 on, an octave higher in the second half
    if bar >= 3:
        octave = 12
        for i, idx in enumerate(LEAD_RIFF):
            if idx is None:
                continue
            m = tones[idx] + octave
            put(env(square(hz(m), BEAT / 4 * 0.95, duty=0.25), d=0.05, s=0.5, r=0.02), t0 + i * BEAT / 4, 0.06, pan=0.15)

# light room reverb, fade, normalise
ir = rng.normal(size=int(SR * 0.6)) * np.exp(-tt(0.6) * 9)
ir[:int(SR * 0.01)] = 0
ir /= np.sqrt(np.sum(ir ** 2))
size = 1 << int(np.ceil(np.log2(N + len(ir))))
for ch in (L, R):
    ch += np.fft.irfft(np.fft.rfft(ch, size) * np.fft.rfft(ir, size), size)[:N] * 0.18
fade = np.ones(N)
fade[-int(SR * 3.0):] = np.linspace(1, 0, int(SR * 3.0))
L *= fade
R *= fade
peak = max(np.abs(L).max(), np.abs(R).max())
L, R = L / peak, R / peak
# soft limiter: lift the fight loop (the KO hit sets the raw peak) without clipping
DRIVE = 1.6
L, R = np.tanh(L * DRIVE) / np.tanh(DRIVE) * 0.55, np.tanh(R * DRIVE) / np.tanh(DRIVE) * 0.55   # sits under the fight sounds

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "fight_music.wav"
pcm = (np.stack([L, R], axis=1) * 32767).astype("<i2")
with wave.open(out, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
with open(out + ".beats.txt", "w") as f:
    f.write("\n".join(f"{b * BEAT:.4f}" for b in range(BARS * 4)))
print(f"Wrote {out}: {DUR:.2f}s, {BPM} BPM, {BARS * 4} beats")
