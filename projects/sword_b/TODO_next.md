# Fight B rework — the user's notes (Dec 14), still to do. No rendering until the user says.
Done: studio-detail sword models `katana_hq` and `longsword_hq` in animkit/props.py (not yet used in choreo.py).
Map: The Tempest spot is flat and clear for at least 21 studs in every direction; the -y side drops 0.75 from 12 to 27 studs, so stay inside 11 there.

1. Walk-in: start further away (x≈24), a wide, confident, slightly bow-legged stride, keyed footfall by footfall (Lf/Rf alternate, so only one foot moves per key).
2. At about 6 s the stand-off is too close (her blade nearly touches his leg). Stop P at x≈4.6 and G at x≈-3.4, and add a dash-in on the 7.54 drop.
3. 35–42 s (video 65–72): after her dash-through, G walks away to about 9 studs and waits; they must not stand close.
4. The music seam at 30 s (video 30 → 60) is on the beat; add a short crossfade there.
5. Ending: white background, black silhouettes, and the decapitation shown in silhouette, done respectfully. She kneels, he pauses with the blade raised, one clean cut, the head falls (Head bone is not connected, so its location can be keyed), he lowers the blade and bows. Fade to white. No inverted impact frame or purple wash inside the silhouette window.
6. Acrobatics and map movement: backflips (lean 0 → -360 with air, free legs, then a one-frame hold key back to 6), front-flip overhead slash, dash-ins with afterimages, cartwheel dodges, spin kicks (Boxing(pr).spin_kick), an aerial tornado spin with both blades. After P starts dual-wielding, push G back across the map.
7. Second-sword reveal shown on screen: energy gathers in his left hand (close-up), a flash, and the blade forms from hilt to tip. From then on both blades are dark purple: Blade gets a black spiral aura and Blade2 an ice aura. Add frame ranges to auras.py, plus keyed material restyles.
8. Use katana_hq for both of Kindred's swords and longsword_hq for both of P's.
Then rebuild with `py make.py build sword_b` and run the overlap check, prop check and stick figures.
