# B1 mutant: draw the persona with an unseeded random.
perl -pi -e 's/random\.Random\(f"persona:\{seed\}"\)/random.Random()/' sim/persona.py
