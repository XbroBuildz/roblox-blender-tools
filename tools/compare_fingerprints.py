"""py -I compare_fingerprints.py a.npz b.npz [a.wav b.wav] [a.json b.json]"""
import sys, numpy as np, hashlib
a, b = np.load(sys.argv[1]), np.load(sys.argv[2])
ok = True
for k in ("frames", "end", "nobj"):
    same = np.array_equal(a[k], b[k]); ok &= same
    print(f"{k:8s}", "same" if same else f"DIFF {a[k][:5]} vs {b[k][:5]}")
for k in ("bones", "cams"):
    if a[k].shape != b[k].shape:
        print(k, "SHAPE DIFF", a[k].shape, b[k].shape); ok = False; continue
    d = np.abs(a[k] - b[k]).max(); ok &= d < 1e-4
    print(f"{k:8s} max diff {d:.2e}")
for k in ("fx", "markers"):
    same = list(a[k]) == list(b[k]); ok &= same
    print(f"{k:8s}", "same" if same else f"DIFF ({len(a[k])} vs {len(b[k])})")
for i in range(3, len(sys.argv), 2):
    ha = hashlib.md5(open(sys.argv[i], "rb").read()).hexdigest()
    hb = hashlib.md5(open(sys.argv[i + 1], "rb").read()).hexdigest()
    ok &= ha == hb
    print(sys.argv[i].split("/")[-1], "same" if ha == hb else "DIFF")
print("MATCH" if ok else "MISMATCH")
