# animkit: how the animation pipeline is laid out

Everything that isn't specific to one video now lives in a reusable package, `animkit/`. Each video is a small
**project** folder containing only its choreography.

```
BlenderRig/
  make.py                 one command per step (build / check / draft / final)
  animkit/                the reusable toolkit
    core.py               the engine: pose channels -> IK -> baked bone rotations (Fighter)
    poses.py              reusable poses: RELAX, STAGGER, LYING, FLOAT, JUMP, VICTORY_V, lying()
    moves/boxing.py       boxing / brawling moves: strike, spin_kick, grab_throw, ground_slam, get_up, bounce
    moves/swords.py       sword moves: stance, circle, swing (hit / parry / dodge), clash, dash, disarm
    motion.py             MotionClip: retarget a motion file (mocap, dances) onto any R15 avatar
    props.py              held props: sword models, hold / release / drop, baking, blade trails, clash sparks
    production.py         Production: the scene being built (characters, beat grid, events, hooks, pipeline)
    separation.py         keeps bodies from passing through each other (except in grapples)
    fx.py                 effects driven by events (bursts, rings, sparks, arcs, dust, cracks, sweat, ghosts, aura)
    camera.py             shots and cuts (follow, handheld drift, shake, crash zooms); SIDE preset
    looks/teal_arena.py   set look: dark hall, teal beams, haze, fog
    compositor.py         impact frames and colour washes
    slowmo.py             slow-motion lead-ins (re-times everything)
    sound.py              music + recorded sfx mix, footsteps, project sound cues
    hud.py                data for the HP bars / name tags
  projects/
    fight_v2/
      project.json        settings: set file, outputs, characters (names, colours), music, look, beat grid
      choreo.py           the fight itself, in beats, plus its camera cuts and special moments
    sword_test/           a 10.7-second sword test (katana vs greatsword) using every sword move; not a real video
  tools/                  fingerprint.py + compare_fingerprints.py (regression check),
                          prop_check.py + stick_sheet.py (props vs hand bones, stick-figure sheets)
  legacy/keyed_fight_v2.py  the old single-file version, kept for reference
```

## Commands (run from the BlenderRig folder)

```powershell
py make.py build fight_v2
```
Builds the scene (`fight_keyed.blend`, audio and HUD data). Nothing is rendered.

```powershell
py make.py check fight_v2
```
Rebuilds and compares the result with the saved v2 baseline (bones, cameras, effects, audio and HUD data).
`MATCH` means the shared code still produces fight v2 exactly. Run it after changing anything in `animkit/`.

```powershell
py make.py draft fight_v2
```
Rebuilds if anything changed, renders a fast 640x360 draft, adds the HP bars, name tags and audio, and writes an mp4 to
`Blender Project/fight/renders/`. Existing videos are never overwritten (a `_2`, `_3`... suffix is added).

```powershell
py make.py final fight_v2
```
Same, at full quality 720p60 (about an hour for fight v2). Renders are resumable: frames already on disk are kept.

`py make.py mux fight_v2 draft` re-does only the HUD, audio and encode step on frames that are already rendered.

## Writing a choreography

```python
pr = Production(project_dir, out_blend, out_wav)    # loads project.json, the set, the characters
G, P = pr["G"], pr["P"]                             # characters by tag (rig order in the set)
b = pr.b                                            # b(6) = frame of beat 6
box = Boxing(pr)

box.strike(P, b(6), "jab", "dodge", dodge="slipL")  # P jabs on beat 6, G slips left
box.strike(G, b(7.5), "cross", "hit", power=1.3)    # G lands a cross; effects, sound, shake, HUD follow from the event
box.spin_kick(P, b(30), power=1.45)
G.K(b(40), "io", **RELAX)                           # key any pose by hand: channels from core.py
MotionClip(pr.path("default_dance_motion.json")).apply(G, b(44), yaw=..., x=..., y=..., first=41)

pr.cuts = [(1, dict(az=0, dist=11.5, z=1.6, lens=24)), (b(6) - 8, dict(az=14, z=2.6, **SIDE))]
pr.slowmo = [b(7.5)]                                # ease into slow motion before these hits
pr.finish(END)                                      # bake -> separate -> fx -> cameras -> look -> slow-mo -> sound -> save
```

Project hooks you can set before `finish()`: `cuts`, `slowmo`, `grapple`, `rising`, `extra_ghosts`, `aura_keys`,
`music_align`, `sound_cues`, `marks`.

## Props (swords and anything else held)

```python
kat = pr.prop("Katana", "katana", glow=pr.tint["G"]).hold(1, G, "R")      # built-in models: katana, greatsword
gs = pr.prop("Greatsword", "greatsword").hold(1, P, "L")                   # held in the left hand

G.K(f, "io", Rh=V((-0.42, 0.62, -0.3)), Rg=V((0, 0.78, 0.62)), Rgk=1, twoh=1)   # blade forward-up, both hands
G.K(t, "in", Rh=V((-0.36, 0.86, 0.2)), aim={"R": point})                   # point the blade at a world point
pr.event(t, "bladeclash", point, dir, "G", 1.5, 7, "blade:Katana", up, ["blade"])
gs.drop(t + 9, t + 44, at=Vector((x, y, 0)), yaw=60)                        # knocked loose, tumbles, lands flat
```

- **Grip channels:**
  - `Rg`/`Lg` is the blade direction, in the chest frame. `Rgk`/`Lgk` is its weight.
  - `Rgr`/`Lgr` rolls the hand around the grip, which turns the edge.
  - `twoh` gives a two-handed grip: `1` puts the left hand under the right on the hilt, `-1` the other way round.
  - `guard()` does not reset these channels, so a fighter keeps the sword's aim through boxing-style moves.
- **`aim=`:** works on any key and is the reliable way to aim, because it allows for leans and twists.
- **Baking:** props are baked from the real hand bones after the bodies, so they never drift out of the hand.
- **Contact:** a blade event's `hand` is `"blade:<prop name>"`. Its position is snapped to the real contact point: where the
  two blades are closest for a `bladeclash`, or the nearest point of the blade for a hit.
- **Warnings:** the build log warns when clashing blades are more than 0.45 studs apart, when a hit misses its target
  by more than 0.8 studs, and when a held blade goes under the floor.
- **Your own models:** `props.load_model(path, name, tip_y, base_y)` loads an object from a .blend file. Model it
  with the grip at the origin, the blade along +Y and the edge toward -Z.
- **Checking a build:** run `tools/prop_check.py` in Blender on the built file. It confirms each prop matches the hand
  bones on every frame, and dumps stick figures that `tools/stick_sheet.py` draws into a sheet.

## Sword moves

```python
from animkit.moves.swords import Swords
sw = Swords(pr)
sw.arm(G, pr.prop("Katana", "katana", glow=pr.tint["G"]), "R")     # right-handed
sw.arm(P, pr.prop("Greatsword", "greatsword", glow=pr.tint["P"]), "L")  # left-handed: every move mirrors itself
sw.stance(G, 1, x=-4.2, y=0)            # stances: mid, high, low, side
sw.circle(10, 60, sep=7.0, rot=20)      # both hold stance and circle / close / open the distance
sw.swing(P, 90, "down", "parry")        # swings: down, diag, rising, horiz, thrust
sw.swing(G, 128, "horiz", "hit")        # results: hit, parry, dodge (dodge="hop" / "side" / "duck" / "sway" / "slipL")
sw.clash(352)                           # both swing at once, the blades cross, grind, both thrown back
sw.dash(G, 452)                         # dashes past, cutting on the way; the opponent reacts a beat late
sw.disarm(G, 560)                       # knocks the opponent's sword out of their hands
```

- **Timing:** each move's frame is the moment of contact. Wind-up, follow-through and recovery are keyed around it,
  so moves can be chained like boxing strikes. Keep a fighter's moves in time order.
- **Contact is solved, not guessed:**
  - The blade is placed so it passes through the contact point: the opponent's head or body for a hit, or a point
    in front of them for a parry or clash.
  - If the fist can't reach where the swing's shape wants it, the fist stays reachable and the blade is swung to
    still pass through the point.
  - A parrying blade meets the cut at whatever point along it keeps the hand comfortable.
- **No lunging into bodies:** lunges stop about 2.7 studs from the opponent and let the blade's reach do the rest, so
  the separation pass doesn't push swords off their targets. Clashes and dashes switch separation off on purpose.
- **Sound and effects:** blade clashes get a synthesized steel clang, camera shake and zoom. Big ones (power 1.8+)
  also get an impact frame, a colour wash and a dip in the music.

## Roblox animations in and out

- **Out:** `export_roblox_anim.py` bakes any R15 rig in a .blend to a Roblox
  KeyframeSequence (.rbxmx) for Studio's Animation Editor or Moon Animator 2.
- **In:** `import_roblox_anim.py` loads a KeyframeSequence (.rbxmx, e.g. made in
  Moon Animator 2) onto an R15 rig as a Blender action:
  `blender -b scene.blend -P import_roblox_anim.py -- Move.rbxmx --rig R15_Rig --start 1 --save out.blend`.
  Sparse keys and Roblox easing styles are honoured. From Python:
  `imp.read_sequences(path)` and `imp.apply(rig, seq, start=frame)`.
- A round trip (export then import) of fight A matches within 0.0004 studs.
- Step-by-step for Studio: `Blender Project/fight/roblox/HOW TO - Roblox animation into Blender.txt`.

## Starting a new project

1. Copy `projects/fight_v2` to a new folder, e.g. `projects/fight_v3`.
2. In `project.json`, change the set file, the output names (so v2 isn't overwritten), the characters and the music.
3. Replace the moves in `choreo.py`.
4. Run `py make.py build fight_v3`.

## Still fight-specific (next steps of the overhaul)

- `hud_overlay.py` still has the two fighter names and colours written in, and it needs a `ko` mark. It should read
  these from project.json and handle fights that end differently.
- `camera.py` anchors are named `"G"`, `"P"`, `"Ghead"` and `"Phead"`, so it assumes two characters.
- The `bladeclash` clang is synthesized. A recorded metal sample (CC0) would sound better.
- Next on the list: sword fight v3 as the first real project on the sword moves, then the hand-animation panel.
