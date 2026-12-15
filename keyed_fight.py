"""Moved: fight v2 is now projects/fight_v2/choreo.py on the animkit pipeline (see ANIMKIT.md).
This shim keeps the old command working:
  blender -b boxing_ring_v2.blend -P keyed_fight.py -- <out.blend> <out_audio.wav>
The original single-file version is in legacy/keyed_fight_v2.py."""
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
_proj = os.path.join(_here, "projects", "fight_v2")
_i = sys.argv.index("--")
sys.argv[_i + 1:] = [_proj] + sys.argv[_i + 1:]
_f = os.path.join(_proj, "choreo.py")
exec(compile(open(_f, encoding="utf-8").read(), _f, "exec"), {"__name__": "__main__", "__file__": _f})
