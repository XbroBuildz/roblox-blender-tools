"""Look for the white / purple map mood (set_*_violet.blend): pale lavender motes and white / purple sparks drifting."""
from .canyon import _disc, drift


def run(pr):
    k = pr.fxkit
    drift(pr, "Mote", k.PUFF, k.M_DUST, 90, [(0.8, 0.76, 0.92)], 0.05, 0.12, seed=6)
    drift(pr, "Ember", _disc("FXEmber"), k.M_GLOW, 36, [(0.75, 0.45, 1.0), (1.0, 0.97, 1.0)], 0.05, 0.35, seed=7)
    print("look violet: lavender motes, white / purple sparks")
