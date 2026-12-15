"""Moved: the engine now lives in animkit/core.py. This shim keeps old scripts working."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from animkit.core import *  # noqa: E402,F401,F403
from animkit.core import GUARD, GUARD_BODY, Fighter, V, clamp, copy_pose, smooth  # noqa: E402,F401
