# Roblox to Blender tools

![A sword fight between two Roblox avatars, rendered in Blender](docs/sword-fight.jpg)

Python scripts that import Roblox avatars into Blender, rig them and render animated fight scenes.

## What it does
- **Import and rig:** `rig_roblox_avatar.py` builds an R15 armature for an avatar exported from Roblox Studio (.obj) and binds the body, accessories and layered clothing to it.
- **Animate:** `fight_lib.py` retargets Mixamo motion capture onto the R15 rig. `animkit/` holds the camera, effects, sound and move libraries (boxing and swords) used to choreograph fights.
- **Build scenes and render:** scripts build the boxing ring, the island swing and the fight projects in `projects/`, then render the video with music.

## How to run
Requires Blender 4.x (its built-in Python runs the scripts) and Roblox Studio for the export.

1. In Roblox Studio, run `studio_prep.lua` from the Command Bar, select your avatar, then right-click > **Export Selection** and save the .obj.
2. Rig it:
   ```
   blender -b -P rig_roblox_avatar.py -- path/to/avatar.obj path/to/avatar.blend
   ```
3. Put an avatar in the island swing scene and render a 720p video:
   ```
   py new_avatar_video.py --obj path/to/avatar.obj --name MyAvatar --render 720
   ```
   See `docs/island-swing-how-to.txt` for the full walkthrough.

Avatars, Mixamo animations and other assets are not included; bring your own.
