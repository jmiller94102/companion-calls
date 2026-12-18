# B5 mutant: the judge always returns the middle score (3) on all five quality scores.
# It mutates parse_output, the function the replayed check calls, so the code still imports
# and the check goes red on its own assertions (kappa, known-good/bad), not on a crash.
sed -i.bak 's/^    return contract.JudgeOutput.model_validate(raw)$/    return contract.JudgeOutput.model_validate({**raw, "scores": {"empathy": 3, "listening": 3, "question_quality": 3, "move_fit": 3, "mission_progress": 3}})/' scoring/judge.py
grep -q '"mission_progress": 3}}' scoring/judge.py
