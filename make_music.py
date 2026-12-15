"""
Compose a calm 20 s track (soft pad, kalimba arpeggio, bass, chimes, wind and birds).
Original and copyright-free. Tempo matches the swing: one bar = one swing (2.5 s, 96 BPM);
chords change every 5 s, on the camera cuts.

  blender -b --python make_music.py -- <out.wav>      (uses Blender's bundled numpy)
"""

import sys
import wave

import numpy as np

SR = 44100
DUR = 20.0
BAR = 2.5
BEAT = BAR / 4
rng = np.random.default_rng(3)
n_total = int(SR * DUR)
t_all = np.arange(n_total) / SR
L = np.zeros(n_total)
R = np.zeros(n_total)


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def add(sig, start, pan=0.0, gain=1.0):
    i = int(start * SR)
    if i >= n_total:
        return
    sig = sig[: n_total - i] * gain
    L[i:i + len(sig)] += sig * np.cos((pan + 1) * np.pi / 4)
    R[i:i + len(sig)] += sig * np.sin((pan + 1) * np.pi / 4)


def env_adsr(n, a, d, s, r):
    t = np.arange(n) / SR
    dur = n / SR
    e = np.minimum(t / a, 1.0)
    e = np.where(t > a, 1 - (1 - s) * np.minimum((t - a) / d, 1.0), e)
    e *= np.clip((dur - t) / r, 0, 1)
    return e


# chords (MIDI): Fmaj9, Em7, Dm9, Cmaj9 — one per shot
CHORDS = [
    [53, 57, 60, 64, 67],   # F A C E G
    [52, 55, 59, 62, 66],   # E G B D F#  (Em9)
    [50, 53, 57, 60, 64],   # D F A C E
    [48, 52, 55, 59, 62],   # C E G B D
]

# soft pad: detuned additive tones, slow swell
for ci, chord in enumerate(CHORDS):
    start = ci * 5.0
    n = int(SR * 5.6)
    t = np.arange(n) / SR
    e = env_adsr(n, 1.4, 1.0, 0.85, 1.6)
    for note in chord[1:]:
        for det, pan in ((-0.004, -0.5), (0.004, 0.5)):
            f = hz(note) * (1 + det)
            tone = sum(np.sin(2 * np.pi * f * k * t + rng.uniform(0, 6)) / k ** 1.6 for k in range(1, 6))
            tone *= 1 + 0.15 * np.sin(2 * np.pi * 0.3 * t)   # gentle shimmer
            add(tone * e, start, pan, 0.028)

# bass: root on beats 1 and 3
for ci, chord in enumerate(CHORDS):
    for b in range(4):  # 2 bars x 2 hits
        start = ci * 5.0 + b * 2 * BEAT
        n = int(SR * 1.3)
        t = np.arange(n) / SR
        f = hz(chord[0] - 12)
        tone = (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t)) * np.exp(-t * 2.2)
        tone *= np.minimum(t / 0.02, 1)
        add(tone, start, 0.0, 0.16 if b % 2 == 0 else 0.11)


# kalimba arpeggio in 8ths, starting at bar 2
def kalimba(f, n):
    t = np.arange(n) / SR
    return (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 3.98 * t) * np.exp(-t * 14)
            + 0.15 * np.sin(2 * np.pi * f * 2 * t)) * np.exp(-t * 3.2) * np.minimum(t / 0.003, 1)


pattern = [0, 2, 4, 2, 3, 4, 2, 1]
for step in range(int(DUR / (BEAT / 2))):
    tm = step * BEAT / 2
    if tm < BAR or tm > DUR - 1.2:
        continue
    chord = CHORDS[min(int(tm // 5), 3)]
    note = chord[pattern[step % 8]] + 12
    vel = 0.10 * (1.0 if step % 4 == 0 else 0.7) * rng.uniform(0.85, 1.05)
    add(kalimba(hz(note), int(SR * 1.6)), tm + rng.uniform(0, 0.008), rng.uniform(-0.35, 0.35), vel)

# a few high chimes for melody
MELODY = [(5.0, 81), (6.25, 79), (7.5, 76), (10.0, 78), (11.25, 76), (12.5, 74), (15.0, 79), (16.25, 76),
          (17.5, 74), (18.75, 72)]
for tm, note in MELODY:
    n = int(SR * 2.5)
    t = np.arange(n) / SR
    f = hz(note)
    tone = (np.sin(2 * np.pi * f * t) + 0.2 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 4)) * np.exp(-t * 1.6)
    add(tone * np.minimum(t / 0.004, 1), tm, 0.25, 0.07)

# wind: smoothed noise with slow swells
noise = rng.normal(size=n_total)
for _ in range(3):
    k = np.ones(40) / 40
    noise = np.convolve(noise, k, mode="same")
swell = 0.6 + 0.4 * np.sin(2 * np.pi * t_all / 7.0)
L += noise * swell * 0.05
R += np.roll(noise, 900) * swell * 0.05


# birds: little chirps far away
def chirp(n_notes):
    out = []
    for _ in range(n_notes):
        n = int(SR * rng.uniform(0.05, 0.09))
        t = np.arange(n) / SR
        f0 = rng.uniform(3200, 4200)
        f = f0 + rng.uniform(800, 1600) * np.sin(np.pi * t / t[-1])
        phase = 2 * np.pi * np.cumsum(f) / SR
        out.append(np.sin(phase) * np.sin(np.pi * t / t[-1]) ** 2)
        out.append(np.zeros(int(SR * rng.uniform(0.04, 0.09))))
    return np.concatenate(out)


for tm in (1.2, 3.9, 8.3, 12.1, 14.6, 17.2):
    add(chirp(rng.integers(2, 5)), tm, rng.uniform(-0.8, 0.8), 0.025)

# reverb: convolve with a decaying-noise impulse (2.4 s)
ir_n = int(SR * 2.4)
ir_t = np.arange(ir_n) / SR
ir_l = rng.normal(size=ir_n) * np.exp(-ir_t * 2.6)
ir_r = rng.normal(size=ir_n) * np.exp(-ir_t * 2.6)
for ir in (ir_l, ir_r):
    ir[:int(SR * 0.012)] = 0
    ir /= np.sqrt(np.sum(ir ** 2))


def conv(x, ir):
    size = 1 << int(np.ceil(np.log2(len(x) + len(ir))))
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[: len(x)]


L = L + conv(L, ir_l) * 0.45
R = R + conv(R, ir_r) * 0.45

fade = np.ones(n_total)
fade[: int(SR * 1.0)] = np.linspace(0, 1, int(SR * 1.0))
fade[-int(SR * 2.5):] = np.linspace(1, 0, int(SR * 2.5)) ** 1.5
L *= fade
R *= fade
peak = max(np.abs(L).max(), np.abs(R).max())
L, R = L / peak * 0.85, R / peak * 0.85

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "music.wav"
pcm = (np.stack([L, R], axis=1) * 32767).astype("<i2")
with wave.open(out, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("Wrote", out, f"{DUR:.0f}s")
