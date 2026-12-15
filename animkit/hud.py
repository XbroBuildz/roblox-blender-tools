"""Export what the HUD overlay needs (hits in output frames, key moments) next to the built .blend."""
import json
import os


def export(pr):
    scene, Fm = pr.scene, pr.Fm

    def out(v):
        return [out(x) for x in v] if isinstance(v, (list, tuple)) else int(round(Fm(v)))

    scene["fight_events"] = [f"{e['frame']}:{e['kind']}" for e in pr.events]
    for k, v in pr.marks.get("scene", {}).items():
        scene[k] = out(v)
    hud = dict(fps=pr.fps, n_out=pr.N_OUT, **{k: out(v) for k, v in pr.marks.get("hud", {}).items()},
               events=[dict(f=int(round(Fm(e["frame"]))), kind=e["kind"], by=e["attacker"],
                            power=round(float(e["power"]), 3), tags=list(e.get("tags", [])))
                       for e in sorted(pr.events, key=lambda e: e["frame"])])
    path = os.path.splitext(os.path.abspath(pr.out_blend))[0] + "_hud.json"
    with open(path, "w") as fh:
        json.dump(hud, fh)
    print("hud data:", path)
