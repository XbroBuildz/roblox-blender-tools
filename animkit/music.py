"""
Music timing for choreography: the beat grid and the track's accents (the sharp hits you can hear), so blade contacts
can land on the music instead of on a fixed step.

    from animkit.music import Track
    tr = Track(pr.path(cfg["music"]["file"]), bpm=142.05)
    tr.beat0                        # the first beat (seconds into the track)
    tr.grid(64, 77, div=2)          # every half beat between 64 s and 77 s
    tr.accents(64, 77, min_gap=0.2) # the loudest sharp hits, at least 0.2 s apart, snapped to the 16th grid
"""
import wave

import numpy as np


class Track:
    def __init__(self, path, bpm, hop=256, win=1024):
        w = wave.open(path)
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        x = np.frombuffer(w.readframes(n), dtype=np.int16).reshape(-1, ch).mean(1) / 32768.0
        w.close()
        frames = (len(x) - win) // hop
        idx = np.arange(win)[None, :] + (np.arange(frames) * hop)[:, None]
        spec = np.abs(np.fft.rfft(x[idx] * np.hanning(win), axis=1))
        freqs = np.fft.rfftfreq(win, 1 / sr)
        self.t = (np.arange(frames) * hop) / sr + 0.004           # onset sits near the window's leading edge
        self.P = 60.0 / bpm

        def flux(lo, hi):
            s = np.log1p(spec[:, (freqs >= lo) & (freqs < hi)] * 10)
            return np.concatenate([[0.0], np.maximum(0, np.diff(s, axis=0)).sum(1)])

        self.hi = flux(2500, 9000)                                   # clashes, snares, hats: the sharp stuff
        self.full = flux(30, 12000)
        # beat phase: the offset where onsets pile up most
        ph = np.linspace(0, self.P, 240, endpoint=False)
        sc = [self.full[((self.t - p) % self.P < 0.025) | ((self.t - p) % self.P > self.P - 0.025)].mean() for p in ph]
        self.beat0 = float(ph[int(np.argmax(sc))])

    def beat(self, k):
        return self.beat0 + k * self.P

    def grid(self, s0, s1, div=1):
        """Beat (div=1), half-beat (2) or quarter-beat (4) times between s0 and s1 seconds."""
        step = self.P / div
        k0 = int(np.ceil((s0 - self.beat0) / step))
        out = []
        while self.beat0 + k0 * step <= s1:
            out.append(self.beat0 + k0 * step)
            k0 += 1
        return out

    def snap(self, s, div=4):
        step = self.P / div
        return self.beat0 + round((s - self.beat0) / step) * step

    def accents(self, s0, s1, min_gap=0.2, top=0.97, div=4):
        """The track's sharp hits between s0 and s1: peaks of high-band onset strength above the `top` quantile of
        the whole track, strongest first when two are closer than min_gap, snapped to the div grid."""
        thr = np.quantile(self.hi, top)
        m = np.nonzero((self.t >= s0) & (self.t <= s1))[0]
        pk = [i for i in m if self.hi[i] > thr and self.hi[i] == self.hi[max(0, i - 6):i + 7].max()]
        pk.sort(key=lambda i: -self.hi[i])
        keep = []
        for i in pk:
            s = self.snap(self.t[i], div)
            if all(abs(s - k) >= min_gap - 1e-6 for k in keep):
                keep.append(s)
        return sorted(keep)
