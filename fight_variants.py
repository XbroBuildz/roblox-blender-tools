"""
Fight choreographies. Each variant is a function that lays out the moves on the beat grid, plus
a .shots(beat) list of (first frame, last frame, camera kind).

G = fighter_a (red corner, -X).  P = fighter_b (blue corner, +X).
Impacts land on beats of the 128 BPM track (beat(k) = frame of beat k at 60 fps).
"""

STEP = 1.5         # how far the attacker steps in
ENGAGE = 1.05      # how far the defender comes forward to meet the exchange
KNOCK = 0.5        # how far a clean hit pushes the defender back
NEUTRAL = {"G": -1.0, "P": 1.0}      # x offsets from the corners' marks: 6.8 studs apart between exchanges


def _exchange(moves, attacker, impact, big=False, ko=False):
    """Both close the distance into the exchange, then back off to their own space."""
    d = 1 if attacker == "G" else -1
    o = "P" if attacker == "G" else "G"
    na, no = NEUTRAL[attacker], NEUTRAL[o]
    hit_a, hit_o = na + STEP * d, no - ENGAGE * d
    if ko:
        moves[attacker] += [(impact - 32, na), (impact - 4, hit_a), (impact + 70, hit_a)]
        moves[o] += [(impact - 32, no), (impact - 4, hit_o)]
        return
    moves[attacker] += [(impact - 32, na), (impact - 4, hit_a), (impact + 24, hit_a), (impact + 56, na)]
    push = KNOCK * (1.8 if big else 1.0)
    moves[o] += [(impact - 32, no), (impact - 4, hit_o), (impact + 12, hit_o + push * d), (impact + 58, no)]


def fight_a(beat, idle, attack, tracks, events, moves):
    """FighterA wins: a boxing match that swings back and forth, then a jab-cross + uppercut KO."""
    for f in "GP":
        tracks[f].add("Fighting Idle", 1, blend=1, loop=True)
        idle(f, beat(4))
    moves["G"] += [(beat(4), 0.0), (beat(8), NEUTRAL["G"])]
    moves["P"] += [(beat(4), 0.0), (beat(8), NEUTRAL["P"])]

    script = [
        # (beat, attacker, attack clip, which strike, reaction clip, kind, block?)
        (10, "P", "Lead Jab", -1, "Body Block", "block", True),
        (14, "G", "Jab Cross", -1, "Head Hit", "face", False),
        (18, "P", "Uppercut", -1, "Stomach Hit", "body", False),
        (22, "G", "Lead Jab", -1, "Body Block", "block", True),
        (26, "P", "Jab Cross", -1, "Head Hit", "face", False),
        (30, "G", "Uppercut", -1, "Big Stomach Hit", "big", False),
        (34, "P", "Lead Jab", -1, "Body Block", "block", True),
        (37, "G", "Jab Cross", -1, "Head Hit", "face", False),
        (40, "G", "Uppercut", -1, "Knocked Out", "ko", False),
    ]
    for k, (b, a, clipname, which, react_clip, kind, block) in enumerate(script):
        impact = beat(b)
        attack(a, clipname, impact, which=which, react=kind, react_name=react_clip, block=block)
        if kind != "ko":
            _exchange(moves, a, impact, big=(kind == "big"))
            nxt = script[k + 1][0] if k + 1 < len(script) else b + 4
            if nxt - b >= 3:                         # settle back into the bouncing guard between exchanges
                for f in "GP":
                    idle(f, impact + 34)
        else:
            _exchange(moves, a, impact, ko=True)
    tracks["G"].add("Victory", beat(44), blend=16, travel=0.0)


fight_a.shots = lambda beat: [
    (1, beat(8) - 1, "wide"),
    (beat(8), beat(12) - 1, "side"),
    (beat(12), beat(16) - 1, "ots_G"),
    (beat(16), beat(20) - 1, "ots_P"),
    (beat(20), beat(24) - 1, "side_far"),
    (beat(24), beat(28) - 1, "ots_P"),
    (beat(28), beat(32) - 1, "low"),
    (beat(32), beat(36) - 1, "side"),
    (beat(36), beat(39) - 1, "ots_G"),
    (beat(39), beat(44) - 1, "ko"),
    (beat(44), 1800, "hero_G"),
]

def fight_b(beat, idle, attack, tracks, events, moves):
    """fighter_b wins: his capoeira (sway, dodges, kicks) beats FighterA's boxing; spinning-kick KO."""
    tracks["G"].add("Fighting Idle", 1, blend=1, loop=True)
    idle("G", beat(4))
    tracks["P"].add("ginga variation 1", 1, blend=1, loop=True)
    moves["G"] += [(beat(4), 0.0), (beat(8), NEUTRAL["G"])]
    moves["P"] += [(beat(4), 0.0), (beat(8), NEUTRAL["P"])]

    def p_guard(at):
        tracks["P"].add("ginga variation 2", at, blend=16, loop=True)

    script = [
        # (beat, attacker, attack clip, which strike, reaction clip, kind)
        (10, "G", "Jab Cross", -1, "esquiva 3", "miss"),          # P sways under the cross
        (14, "P", "martelo 2", -1, "Head Hit", "face"),            # hammer kick to the head
        (18, "G", "Uppercut", -1, "Stomach Hit", "body"),          # FighterA gets one back
        (22, "P", "bencao", -1, "Big Stomach Hit", "big"),         # push kick to the body
        (26, "G", "Lead Jab", -1, "esquiva 5", "miss"),
        (30, "P", "meia lua de frente", -1, "Head Hit", "face"),   # crescent kick
        (34, "G", "Jab Cross", -1, "Body Block", "block"),
        (37, "P", "chapa 2", -1, "Stomach Hit", "body"),
        (41, "P", "armada", -1, "Dying", "ko"),                    # spinning kick: knockout
    ]
    for k, (b, a, clipname, which, react_clip, kind) in enumerate(script):
        impact = beat(b)
        attack(a, clipname, impact, which=which, react=kind, react_name=react_clip, block=(kind == "block"))
        if kind != "ko":
            _exchange(moves, a, impact, big=(kind == "big"))
            idle("G", impact + 34)
            p_guard(impact + 34)
        else:
            _exchange(moves, a, impact, ko=True)
    tracks["P"].add("capoeira", beat(45), blend=16, travel=0.0)
    tracks["P"].add("Victory", beat(52), blend=18, travel=0.0)


fight_b.shots = lambda beat: [
    (1, beat(8) - 1, "wide"),
    (beat(8), beat(12) - 1, "ots_P"),
    (beat(12), beat(16) - 1, "side_far"),
    (beat(16), beat(20) - 1, "ots_G"),
    (beat(20), beat(24) - 1, "low"),
    (beat(24), beat(28) - 1, "side"),
    (beat(28), beat(32) - 1, "ots_G"),
    (beat(32), beat(36) - 1, "side_far"),
    (beat(36), beat(40) - 1, "ots_P"),
    (beat(40), beat(45) - 1, "ko_G"),
    (beat(45), 1800, "hero_P"),
]

VARIANTS = {"A": fight_a, "B": fight_b}
