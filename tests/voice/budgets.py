"""Latency budget (milestone A3). Locked: changing a number needs a TEST-CHANGE decision."""

P95_BUDGET_S = 2.5   # nearest-rank p95, end of her speech to the companion's first audio
REPLAYS = 20
MIN_SAMPLES = 20     # fewer than this and there is no p95 to speak of
TAIL_S = 6.0         # each replay plays the last seconds of a resident clip, at real speed
QUIET_S = 1.0        # the companion must be silent for her last second
MIN_WORD_RECALL = 0.6  # of the words in that stretch, per replay
