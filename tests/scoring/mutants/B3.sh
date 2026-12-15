# B3 mutant: pauses are counted from the wrong timestamp (the earlier word's start, not its end).
sed -i.bak 's/later\["start_ms"\] - earlier\["end_ms"\]/later["start_ms"] - earlier["start_ms"]/' scoring/metrics.py
