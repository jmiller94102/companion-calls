# B2 mutant: the extractor returns an empty list.
printf '\n\ndef extract(*args, **kwargs):\n    return []\n' >> scoring/extractor.py
