# Companion calls: architecture for later features

Dec 13, 2026 · @John Lee

Saved in the repo as `docs/architecture-future.md`. The matchmaker interview, a set of companion archetypes and matching residents with shared interests are out of scope for the 4-day build. JM decided on 2026-12-13 that there are no characters now: archetypes are to emerge later from the data and are not predefined. The build keeps these features possible by keeping the right data and by two conventions below; nothing here adds a milestone or a contract change.

## Later features and the parts they reuse

Each later feature is a new persona, a new kind of mission goal or a new table on top of parts the build already makes. None needs a change to the live voice loop, the director or the judge.

| Later feature | What it does | Reuses from the 4-day build | Adds later |
| --- | --- | --- | --- |
| Matchmaker interview | A separate companion config calls a resident to learn their interests and what they are curious about, after asking whether they want to be matched with a friend | The live call path, `load_context`, missions with goals, the post-call extractor writing `facts` (hobby, preference) | An interview companion config, an interests list per resident, a matching consent |
| Companion archetypes, found later | Residents are grouped by how they talk and what they enjoy, and a small set of companion archetypes is shaped from those groups; none is predefined now | Every turn and the `call_transcripts` view, `facts` with category hobby and preference, `episodes`, `stories`, the engagement columns in `call_speech_metrics`, `resident_ratings`, `judge_reviews`, the sim A/B harness | A grouping job over the kept data, a config per archetype once the groups are known, an archetype key on calls and a per-archetype engagement view |
| Matching residents | The companion suggests a real meeting with another resident who shares an interest, such as the garden club | `events.tags`, the `social` goal kind, `event_followups` outcomes, the guardrail that the companion encourages real-world contact | A matches table, a two-sided opt-in, a planner rule that adds a `social` goal |
| Screen-free over earbuds | The same calls reach a resident through earbuds instead of a phone | Pipecat transport; nothing in the data model depends on the phone | A second transport in `voice/` |

## Foundation check against contract v1

Contract v1.1 covers all four foundation points. The first draft found one gap, that no row says which persona ran a call. JM chose on 2026-12-13 to add no persona, character or archetype field now, so the build keeps the data instead, and a column can be added later as an additive change once archetypes exist.

| Foundation point | What contract v1.1 already has | Gap | Change in the 4-day build |
| --- | --- | --- | --- |
| Resident profile kept apart from conversation logic | `residents.persona_notes`, `facts` with category hobby and preference, `people`, `episodes`, `stories`, all keyed by `resident_id`; one read path, `voice/precall.py: load_context(resident_id, call_id)`, used by live and sim alike | Interests are free text in `facts`, not a list; `load_context`'s dict shape isn't written down yet | None to the contract. Decision F2: the resident profile and the companion config are separate top-level keys in `load_context`'s dict |
| One companion config, not code | Nothing: the plan has one companion prompt (section 7), and the voice is still to be picked | A hard-coded prompt in `voice/brain.py` would make later archetypes a rewrite | Decision F2: the companion's prompt and voice live in one config file that `brain.reply` reads, not in code |
| Data kept for later grouping | Every turn in `turns` and the `call_transcripts` view; `facts` with category hobby and preference; `episodes` and `stories`; per call: `calls.status`, `duration_s`, `end_reason`; `call_speech_metrics.talk_share`, `laughs`, `self_raised_topics`, `short_answer_ratio`; `resident_ratings`; `judge_reviews` scores; `event_followups.outcome` | No column says which companion config ran a call; with one config in the build, none is needed | None (JM, 2026-12-13). CONTRACT.md v1.1 says the build never deletes turns or hobby and preference facts, and `expires_on` is never set on interests |
| Consent and privacy early | `consents` with a row per kind (calls, speech\_analysis, family\_update, recording) and `share_with`; `share_level` share, private, sensitive on memory tables; `turns.private`; the family job reads `share` only | No consent kind or `share_with` value for sharing with other residents | None now: enums are text checks, so adding a consent kind later is one line. Decision F3 puts one consent check in `db/contract.py` so later kinds go through it |

## Proposed decisions for the 4-day build

F1 is withdrawn. F2 and F3 are proposals, not yet in docs/DECISIONS.md. 0-integrator applies them on main on day 1, before A-voice locks milestone A6, because A6's check compares `load_context` output to an exact JSON file.

### F1. Withdrawn: no persona key

The first draft proposed a `calls.persona_key` column (contract v2). JM decided on 2026-12-13 that there are no characters now and that archetypes are not predefined, so there is no migration 002 and `schema_meta` stays at version 1. When archetypes exist, a key column can be added then as an additive change, with the contract's usual migration, changelog line and decision entry.

### F2. Convention: the companion config and the `load_context` shape (A-voice, logged in DECISIONS.md)

- The companion's prompt and voice live in `voice/companion.yaml` with `version`, `voice` (the Kokoro voice id), `speaking_rate`, `tone` and `prompt`. Picking the voice on day 1 means writing it here. There is one file and no catalogue; it is not a character.
- `load_context` returns the resident profile and the companion config as separate top-level keys, `resident` and `companion`; memory, mission and events keep their own keys. `brain.reply` reads only `context["companion"]` for how it speaks.
- No prompt text is written as a string literal in `voice/brain.py` or `voice/director.py`.
- No contract change: the config file sits inside `voice/`, and the dict shape is a shared-function decision, so it goes in DECISIONS.md.

### F3. Convention: one consent check (0-integrator, `db/contract.py`)

- Add `has_consent(resident_id, kind, share_with=None) -> bool` to `db/contract.py`. A missing row, `consented = false` or a set `withdrawn_at` all return false.
- The family job, speech analysis and recording use it instead of their own queries. A later matching consent then goes through the same function.
- This is a new shared function, so it is logged in DECISIONS.md and listed under Shared functions in CONTRACT.md. If day 1 runs short, it can wait: the family job's own query works for the hackathon.

## What later builds add

None of these is built in the hackathon. Each is additive under the contract's rules: new tables, nullable columns and new enum values.

| Later change | Shape | Why it waits |
| --- | --- | --- |
| Interests list | `resident_interests (resident_id, tag, source, confidence, share_level, data_source)`, tags from the same list as `events.tags` | Only the matchmaker and matching read it |
| Interview calls | `calls.kind` daily or interview, and a goal kind `interview` | The demo has only daily calls |
| Matching consent | consent kind `interest_matching` and `share_with` value `residents` | No resident data crosses to another resident in the build |
| Matches | `resident_matches (resident_a_id, resident_b_id, shared_tags, suggested_call_id, outcome)` | Needs the interests list and two-sided consent first |
| Archetypes | A grouping of residents from kept turns and interests, then an archetype key on `calls` and a config per archetype | The groups have to come from real data first; none is predefined (JM, 2026-12-13) |

## Rules for matching residents

Matching is the first feature where one resident's information reaches another resident, so these rules hold before it ships.

1. Both residents opt in, each with an `interest_matching` consent row. No row means no matching.
2. Matching reads only the interests list. It never reads `episodes`, `facts`, `people`, `stories`, `turns` or anything health-related.
3. `private` and `sensitive` rows never feed matching, the same rule the family update follows.
4. The companion suggests a meeting at a real place or event and names the shared interest only. It never arranges the meeting, and it drops the suggestion if the resident says no.
5. Every companion config, the matchmaker included, says it is an AI when asked and follows the same guardrails.
6. Fake, sim and live data stay apart: a sim resident is never matched with a live one.
