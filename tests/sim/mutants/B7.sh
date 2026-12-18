# B7 mutant: turn missions off in the "on" run (no mission planned, so no goal is steered
# to or covered while the run still says missions_on).
sed -i.bak 's/^            if missions:$/            if False:  # mutant: missions off in the on run/' sim/day.py
grep -q 'mutant: missions off in the on run' sim/day.py
