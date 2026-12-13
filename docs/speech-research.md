# Speech signs of decline: research notes for the companion

Dec 12, 2026 · @John Lee

Daily calls can give a clinician a useful record of how someone's speech changes over weeks and months, but published speech models are right only about 4 times in 5, so the companion should flag change for a clinician to review, never diagnose. The strongest signal for this product is change against the person's own baseline, not any single call.

## What the research shows

Speech changes early in cognitive decline because talking draws on memory, word retrieval, planning and motor control at once. Studies mostly use short tasks like describing a picture, but a few use everyday conversation and phone calls.

- **Word-finding trouble:** more pauses inside sentences, more "um" and "uh", more vague words like "thing" or "stuff", and more pronouns in place of nouns.
- **Smaller vocabulary in use:** lower lexical diversity (fewer different words per 100 words).
- **Less information per sentence:** lower idea density, meaning fewer distinct facts or ideas per 10 words. In the [Nun Study](https://jamanetwork.com/journals/jama/article-abstract/396775), low idea density in essays written around age 22 was linked to Alzheimer's decades later.
- **Simpler grammar and less coherence:** shorter sentences, fewer linking words, drifting off topic.
- **Repetition:** the same question or story within a call, and across calls on different days. A small [IBM study of real phone calls](https://pmc.ncbi.nlm.nih.gov/articles/PMC6996758/) found that repeating topics about a week apart was the single best marker.
- **Timing:** slower speech, longer and more frequent pauses, slower replies.

[Fraser and colleagues (2016)](https://pubmed.ncbi.nlm.nih.gov/26484921/) grouped these into four kinds of change: meaning (semantic), sentence structure (syntactic), amount of information, and sound (acoustic).

## Signs of other health changes

The evidence is real for a few conditions besides dementia, but weaker, and the signs overlap.

| Condition | Speech signs reported | Strength of evidence |
| --- | --- | --- |
| Depression in later life | Slower, flatter speech, longer pauses, lower pitch range, more "I" and sad words ([DeSouza et al. 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC8450440)) | Moderate; small studies, overlaps with dementia |
| Parkinson's disease | Flat pitch and loudness, blurred consonants and vowels, odd rate, long pauses; flat pitch can appear years before motor symptoms ([Rusz et al. 2024](https://discovery.ucl.ac.uk/id/eprint/10199013/1/RuszKrackTripoliti24.pdf)) | Strong in clinic recordings, weaker over phones |
| Worsening heart failure | Voice changes from fluid in the lungs; one app caught 71% of events about 3 weeks early, with about 3 false alarms per patient per year ([American Heart Association, 2023](https://newsroom.heart.org/news/ai-phone-app-detected-worsening-heart-failure-based-on-changes-in-patients-voices)) | Early; same sentences read daily, not free talk |
| Hearing loss, fatigue, breathing trouble | No validated speech marker found. Counting "what?" and "say that again" is a reasonable signal to track, but that is my suggestion, not a tested one | Weak |

## How accurate published models are

Results cluster around 75 to 80% accuracy, mostly on small, English-speaking groups.

| Study | What they used | Result |
| --- | --- | --- |
| [Jafari et al. 2025, meta-analysis](https://pmc.ncbi.nlm.nih.gov/articles/PMC12560767/) | 54 studies of mild cognitive impairment (MCI) vs healthy | Sensitivity 80%, specificity 77%, AUC about 0.78 |
| [ADReSS challenge 2020](https://arxiv.org/pdf/2004.06833) | 156 people describing one picture, balanced by age and sex | Baseline 75% from words, 62.5% from sound; MMSE estimate off by about 5 points |
| [Fraser et al. 2016](https://pubmed.ncbi.nlm.nih.gov/26484921/) | 167 people with Alzheimer's, 97 controls (DementiaBank) | Over 81% accuracy |
| [Boston University 2024, Framingham](https://www.bu.edu/hic/2024/06/25/the-brink-boston-university-ai-method-early-prediction-alzeimers) | 166 people with MCI, transcribed test sessions | 79% accuracy predicting Alzheimer's within 6 years |
| [Yamada et al. 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC6996758/) | 15 people, 1,032 real check-in phone calls in Japanese | AUC 0.91 for cross-day topic repetition, but only 2 people had Alzheimer's |

At 80% sensitivity and 77% specificity, if 1 in 10 people called has MCI, only about 28% of flags would be right (my arithmetic). That is why flags should prompt a clinician's look, not a conclusion.

## Limits and bias to plan for

- **Accent and dialect:** speech-to-text made almost twice as many errors for Black speakers as white speakers in [a 2020 study of five commercial systems](https://pmc.ncbi.nlm.nih.gov/articles/PMC7149386) (word error rate 0.35 vs 0.19). Transcript errors look like language decline.
- **Education and language:** vocabulary and idea density track schooling and native language, so compare each person only with themselves.
- **English bias:** most models were trained on English speakers in memory clinics, not people at home ([Jafari et al. 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12560767/)).
- **Phone audio:** phone lines carry a narrow, compressed sound, and voice measures like jitter and shimmer are sensitive to noise and device ([Rusz et al. 2024](https://discovery.ucl.ac.uk/id/eprint/10199013/1/RuszKrackTripoliti24.pdf)). Treat sound measures as relative change only.
- **Look-alikes:** depression, hearing loss, a cold, new medicines, dentures, tiredness or a bad line all change speech. Depression and early dementia share many signs.
- **One call means little:** topic, mood and time of day move every measure. Trends over weeks are what count.

## Consent, ethics and regulation

- **Screening support, not diagnosis.** The companion never tells the person it suspects decline. Flags go to a clinician, or to a family member only if the person agreed.
- **Separate, clear consent.** Ask for speech analysis on its own, apart from agreeing to the calls, while the person can still decide, and name who sees the results. Let them pause it or delete data at any time.
- **FDA.** Under the [FDA's clinical decision support guidance (January 2026)](https://www.fda.gov/media/109618/download), software that analyzes a sound signal fails the first test for exemption and is treated as a medical device; its own example is analyzing coughs or recited sentences to diagnose an illness. Advice shown to patients rather than clinicians is also a device. So any claim to detect dementia or illness likely needs an FDA route. For the hackathon, label it a research prototype that reports "changes in conversation". This is not legal advice.
- **HIPAA.** A company that runs the service for a doctor, hospital or health plan is a business associate and needs agreements with vendors like Deepgram and its host; an app people pick for themselves generally is not ([HHS scenarios](https://hhs.gov/sites/default/files/ocr-health-app-developer-scenarios-2-2016.pdf)). Non-HIPAA apps still face FTC rules ([FTC tool](https://www.ftc.gov/business-guidance/resources/mobile-health-apps-interactive-tool)).
- **Keep the AI honest.** Compute the numbers with plain code. Let the language model only summarize them, quoting the person's actual words, so it cannot invent a symptom.

## What we can compute in this hackathon

Most useful measures come straight from Deepgram's words and their start and end times. Turn on `filler_words=true`, because [Deepgram drops "um" and "uh" by default](https://developers.deepgram.com/docs/filler-words). Sound measures need the call recording plus [Parselmouth](https://parselmouth.readthedocs.io/) (Praat in Python) or openSMILE's [GeMAPS](https://research.utwente.nl/en/publications/the-geneva-minimalistic-acoustic-parameter-set-gemaps-for-voice-r/) set. Text measures need spaCy for parts of speech. All are free.

| Metric | How to compute | Source data | Per call | Over time |
| --- | --- | --- | --- | --- |
| Speech rate | Person's words per minute of their own talk time | Transcript + timestamps | Yes | 7-day median vs baseline |
| Pauses | Gaps over 250 ms inside a turn; count over 2 s; share of turn time silent | Timestamps | Yes | Trend |
| Fillers | "um" and "uh" per 100 words | Transcript (filler\_words on) | Yes | Trend |
| Reply delay | Time from companion finishing to the person's first word | Pipecat turn events | Yes | Trend |
| Lexical diversity | Moving-average type-token ratio over 50-word windows | Transcript | Yes | Trend |
| Pronoun and vague-word rate | Pronouns per noun; "thing", "stuff", "you know" per 100 words | Transcript + spaCy | Yes | Trend |
| Idea density | Verbs, adjectives, adverbs, prepositions and conjunctions per 10 words (an approximation) | Transcript + spaCy | Yes | Trend |
| Sentence length | Mean words per utterance | Transcript | Yes | Trend |
| Repeats within a call | Near-identical sentences or questions | Transcript | Yes | Count per week |
| Repeats across days | Same story or question as a call 3 to 10 days earlier, by text-embedding similarity | Transcripts + memories table | No | Count per week |
| Recall of past talk | Does the person remember something they shared last week when the companion brings it up naturally | Judge job | Yes | Rate per month |
| Mood words | First-person and sad or negative words per 100 words | Transcript | Yes | Trend |
| "Say that again" requests | Count per call | Transcript | Yes | Trend |
| Pitch and loudness range | Standard deviation of pitch and of loudness | Audio + Parselmouth | Yes | Trend |
| Voice quality | Jitter, shimmer, harmonics-to-noise ratio | Audio + Parselmouth | Yes | Trend only |
| Call quality | Deepgram mean word confidence, noise estimate | Transcript + audio | Yes | Used to drop bad calls |

How to turn this into flags (suggested starting points, not validated):

1. Build each person's baseline from their first 10 good-quality calls, storing median and spread per metric.
2. After each call, the judge job computes the metrics and skips the call if quality is poor or the person spoke under 2 minutes.
3. Weekly, the mission updater compares the 7-day median with the baseline and raises a flag only when several metrics move the same way for 2 weeks in a row.
4. Quiz-style memory tests stay out of the calls. Recall is noticed only when the companion mentions past topics as a friend would.

## Clinician summary format

One page per person per month, sent only to the clinician the person chose.

```markdown
Conversation change summary: [Name], [month]
Calls analysed: 24 of 28 (4 dropped for poor line quality)
Research prototype. Not a diagnosis.

Changes against this person's own baseline (first 10 calls, March)
- Long pauses: up from 3 to 7 per 10 minutes, steady for 3 weeks
- Words per minute: 128 to 112
- Same story told on different days: 5 times this month, 1 last month
- Mood words: no change

Examples (with call dates)
- 4 Nov and 11 Nov: told the story of the flooded garage as new both times
- 18 Nov: "I went to the... the thing, where you get the... the stamps"

Other possible reasons noted in calls: mentioned a cold on 15 Nov
Suggested next step: clinician's own assessment if appropriate
```

The numbers in this example are invented to show the layout.

## Database fields to add

> **Superseded for the build (2026-12-13):** the SQL below is the research sketch. The data contract (CONTRACT.md) is the only schema the build uses: it keys rows by resident\_id, not person\_id, and keeps speech-analysis consent in its consent table, not a separate speech\_analysis\_consent table. Build from the contract, not from this section.

```sql
-- one row per analysed call
create table call_speech_metrics (
  call_id uuid primary key references calls(id),
  person_id uuid not null references people(id),
  call_started_at timestamptz not null,
  features_version text not null,          -- so metrics stay comparable
  quality_ok boolean not null,
  asr_mean_confidence real,
  user_speech_seconds real,
  word_count int,
  words_per_minute real,
  pause_count int,
  long_pause_count int,                    -- over 2 s
  pause_ratio real,
  fillers_per_100w real,
  reply_delay_ms_median int,
  mattr real,                              -- lexical diversity
  pronoun_noun_ratio real,
  vague_words_per_100w real,
  idea_density real,
  mean_utterance_words real,
  repeats_within_call int,
  repeats_across_days int,
  recall_hits int,
  recall_misses int,
  mood_words_per_100w real,
  clarification_requests int,
  f0_sd_hz real,
  intensity_sd_db real,
  jitter real,
  shimmer real,
  hnr_db real
);

-- each person's baseline per metric
create table speech_baselines (
  person_id uuid references people(id),
  metric text,
  median real,
  spread real,                             -- median absolute deviation
  n_calls int,
  window_start date,
  window_end date,
  primary key (person_id, metric)
);

-- flags waiting for a clinician
create table clinician_flags (
  id uuid primary key,
  person_id uuid references people(id),
  created_at timestamptz default now(),
  metrics jsonb,                           -- which moved, by how much
  excerpts jsonb,                          -- quotes with call ids
  summary text,
  status text check (status in ('new','reviewed','dismissed')),
  reviewed_by text,
  reviewed_at timestamptz
);

-- consent, kept apart from call consent
create table speech_analysis_consent (
  person_id uuid primary key references people(id),
  consented boolean not null,
  share_with text,                         -- clinician or family contact
  consent_text_version text,
  consented_at timestamptz,
  withdrawn_at timestamptz
);
```

For the demo, use made-up personas with scripted calls rather than real people's recordings.

## Sources

- Jafari, Andrew, Rockwood. [Diagnostic utility of speech-based biomarkers in MCI](https://pmc.ncbi.nlm.nih.gov/articles/PMC12560767/). Age and Ageing, 2025.
- Luz et al. [Alzheimer's Dementia Recognition through Spontaneous Speech: the ADReSS Challenge](https://arxiv.org/pdf/2004.06833). 2020.
- Fraser, Meltzer, Rudzicz. [Linguistic features identify Alzheimer's disease in narrative speech](https://pubmed.ncbi.nlm.nih.gov/26484921/). J Alzheimer's Disease, 2016.
- Boston University. [AI method for early prediction of Alzheimer's](https://www.bu.edu/hic/2024/06/25/the-brink-boston-university-ai-method-early-prediction-alzeimers) (Alzheimer's & Dementia, 2024).
- Yamada, Shinkawa, Shimmei. [Atypical repetition in daily conversation on different days](https://pmc.ncbi.nlm.nih.gov/articles/PMC6996758/). JMIR Mental Health, 2020.
- Snowdon et al. [Linguistic ability in early life and later cognitive function: the Nun Study](https://jamanetwork.com/journals/jama/article-abstract/396775). JAMA, 1996.
- DeSouza et al. [Natural language processing to detect late-life depression](https://pmc.ncbi.nlm.nih.gov/articles/PMC8450440). Frontiers in Psychiatry, 2021.
- Rusz, Krack, Tripoliti. [Digital speech biomarkers in Parkinson's disease](https://discovery.ucl.ac.uk/id/eprint/10199013/1/RuszKrackTripoliti24.pdf). Neuroscience and Biobehavioral Reviews, 2024.
- American Heart Association. [Phone app detected worsening heart failure from voice changes](https://newsroom.heart.org/news/ai-phone-app-detected-worsening-heart-failure-based-on-changes-in-patients-voices). 2023 (not yet peer reviewed at the time).
- Koenecke et al. [Racial disparities in automated speech recognition](https://pmc.ncbi.nlm.nih.gov/articles/PMC7149386). PNAS, 2020.
- FDA. [Clinical Decision Support Software guidance](https://www.fda.gov/media/109618/download), January 2026.
- HHS. [Health app use scenarios and HIPAA](https://hhs.gov/sites/default/files/ocr-health-app-developer-scenarios-2-2016.pdf).
- FTC. [Mobile Health Apps Interactive Tool](https://www.ftc.gov/business-guidance/resources/mobile-health-apps-interactive-tool).
- Deepgram. [Filler words](https://developers.deepgram.com/docs/filler-words).
- Eyben et al. [GeMAPS acoustic parameter set](https://research.utwente.nl/en/publications/the-geneva-minimalistic-acoustic-parameter-set-gemaps-for-voice-r/). IEEE Trans. Affective Computing, 2016.
- [Parselmouth](https://parselmouth.readthedocs.io/), Praat in Python.
