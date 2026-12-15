"""Look for set_ruins.blend: pale dust motes and a few embers drifting around the fight."""
from .canyon import _disc, drift


def run(pr):
    k = pr.fxkit
    drift(pr, "Mote", k.PUFF, k.M_DUST, 80, [(0.6, 0.62, 0.66)], 0.05, 0.12, seed=6)
    drift(pr, "Ember", _disc("FXEmber"), k.M_GLOW, 30, [(0.7, 0.35, 1.0), (1.0, 0.15, 0.2)], 0.05, 0.35, seed=7)
    print("look ruins: drifting motes and embers")
