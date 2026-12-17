# B4 mutant: raise the flag threshold ten times (30 metrics must move the same way for two
# weeks, when only 5 are tracked), so the decline persona is never flagged.
sed -i.bak 's/^MIN_METRICS_MOVED = 3\([^0-9].*\)*$/MIN_METRICS_MOVED = 30/' scoring/flags.py
grep -q '^MIN_METRICS_MOVED = 30' scoring/flags.py
