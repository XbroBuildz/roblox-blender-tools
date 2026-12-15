"""
animkit: a pose-to-pose animation toolkit for Roblox R15 avatars in Blender.

  core        the engine: pose channels -> IK -> baked bone rotations (Fighter)
  poses       reusable poses (RELAX, STAGGER, LYING, ...)
  moves/      move libraries that key characters (boxing.py: strikes, kicks, throws, footwork)
  motion      retarget motion files (mocap / dances) onto any R15 character
  production  a scene being built: characters, beat grid, story events, project hooks, the pipeline
  separation  keep bodies from passing through each other
  fx          effects driven by events     camera     shots and cuts
  looks/      set dressing / lighting      compositor impact frames and washes
  slowmo      slow-motion lead-ins         sound      music + sfx mix
  hud         per-frame data for HP bars / name tags

A project is a folder in BlenderRig/projects/ with project.json + choreo.py (see make.py).
"""
