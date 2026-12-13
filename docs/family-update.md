# Weekly family update: design

Dec 12, 2026 · @John Lee

## Purpose and tone

The weekly family update is a short, warm note that helps family feel close to their loved one between visits. It answers one question: "How has Mom been this week, and what's been lighting her up?"

It is not a health report, a test result or a lesson. It reads like a note from a kind neighbor who sat with her for coffee every day.

- **Feeling it leaves behind:** reassured, connected, a little proud of her.
- **Voice:** warm, specific, plain. Her words where we have them, not ours.
- **Length:** readable in under two minutes on a phone.
- **Promise to the family:** real moments from real conversations, nothing invented, nothing scored.
- **Promise to the older adult:** this is her story, told with her say over what is shared.

## What families want to hear

Families feel best when updates are regular, specific and honest, and when the person they love is treated as capable, not as a patient.

- **Regular beats occasional.** In a 2020 survey of 174 family members of long-term care residents, phone, email and mail contact were linked to greater peace of mind, and families who got news through several channels kept the most positive view ([Staying in Touch During COVID-19](https://pmc.ncbi.nlm.nih.gov/articles/PMC8754813/)).
- **Good communication helps the older adult too.** Better family-provider communication was linked to fewer depressive symptoms in assisted living residents ([Family members' communication with long-term care providers](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9766670/)).
- **Concrete daily details land.** Families ask about meals, activities and mood, and specific details mean more than "she's doing fine" ([Care.com guide on getting updates from senior care](https://www.care.com/c/getting-updates-from-senior-care-facility/)).
- **Dignity and control come first.** Older adults worry about losing independence and want to be asked, not decided for ([Stanford Center on Longevity](https://longevity.stanford.edu/what-aging-parents-want-the-kids-to-know/)).

What this means for the update: send it on a fixed day, fill it with her own moments and words, and give family something to do with it, like a topic for their next call. The rest of this design follows from that.

## Report sections

Every update has the same six short sections, in this order, so family learns where to look. A section with nothing real to say is left out rather than padded.

| Section | What it holds | Length |
| --- | --- | --- |
| The week in a sentence | One warm line that sets the feeling: "A cheerful week, with a lot of talk about the garden." | 1 sentence |
| Moments of joy | 2 to 3 things that lit her up, with a short quote where we have one | 2 to 3 bullets |
| A story she told | One memory she shared this week, retold in a few lines, in her words where possible | 3 to 4 sentences |
| People on her mind | Names she mentioned and how, such as "She's proud Lily made the swim team" | 1 to 3 bullets |
| Things to talk about | Two or three openers for the family's next call, tied to what she brought up | 2 to 3 bullets |
| A gentle note | Only when needed: a soft nudge to connect, never a finding (see the next section) | 0 to 1 sentence |

The week in a sentence and Things to talk about are the heart of it. The first gives the feeling, the second turns the report into a reason to call.

## What never goes in, and how concerns are handled

The family update carries feelings and moments, never findings. Anything that looks like a concern goes to the clinician pathway, and family gets at most a gentle nudge to connect.

**Never in the family update:**

- Scores, trends or flags from the judge job (speech markers, word-finding, repetition, sentiment numbers)
- Words like decline, cognitive, memory loss, confusion, diagnosis, risk, symptom
- Medication, falls, pain or health details, unless she asked for them to be passed on
- Counts that invite worry, such as "she repeated this story 4 times"
- Anything she said in confidence or asked to keep private
- Complaints about a family member, in any form
- Guesses about how she feels that she didn't say

**How concerns are routed instead:**

1. The judge or mission job flags something (a fall mentioned, a sharp change in mood, missed calls, distress). That flag goes to the clinician or care contact pathway, never to this report.
2. The family update for that week stays warm and true. It does not pretend the week was perfect, and it does not raise the concern.
3. If connection would help, the gentle note says so softly: "She mentioned missing you a few times this week. A call might be a lovely surprise."
4. Urgent safety issues (she says she fell and can't get up, or talks about not wanting to live) never wait for a weekly report. They follow the real-time escalation path set up with the family and her care contact.

**Rules for the gentle note:**

- At most one per update, and many weeks have none.
- It always suggests a kind action (call, visit, send a photo), never a conclusion.
- It is based on something she said, not on a score.
- If three weeks in a row would need one, that is a signal for the clinician pathway, not a stronger note.

## Escalation: when a flag is open

Before every send, the generator checks for open flags and picks one of three modes: normal, quiet or hold. Code always picks the safer mode, staff can change it, and the model never chooses.

It reads two sources: open clinician flags from the speech analysis (see Speech signs of decline: research notes for the companion), and open alerts from operations monitoring (crisis, abuse or neglect, scam, guardrail fails, weekly trends).

| Mode | When | What family gets |
| --- | --- | --- |
| Normal | No open flags or alerts | The usual note |
| Quiet | An unreviewed clinician flag, an open weekly-trend alert, or an open same-day alert (such as a scam mention with no loss) | A shorter note: days spoken, one or two real moments, things to talk about. No week-in-a-sentence verdict, no upbeat claims about how she's doing, no gentle note |
| Hold | Any urgent alert (crisis, abuse or neglect, active scam) in the last 7 days, or staff set a hold | No email until a staff member has spoken with the family |

**Who decides and when it resumes:**

- Quiet goes back to normal once staff mark the flag reviewed or dismissed.
- Hold ends only when a care coordinator records that they spoke with the family and sets a resume date. The first note after a hold is always quiet.
- A coordinator can move any person up to hold at any time, and down only after reviewing the flag.
- A hold is the one exception to sending every week. If family asks why a note didn't come, a person answers, not the app.

**Rules that always hold:**

- Never contradict staff. If staff have told the family about a concern, the next note never implies all is well. A staff note on the person can tell the generator what family already knows.
- Never hint at the flag. A quiet note doesn't explain why it's shorter, and a hold sends nothing automatic.
- Consent still applies. What staff may tell family about a concern follows her consent and the share\_with setting for speech analysis. A flag never widens what is shared.
- If an abuse or neglect concern involves someone on the recipient list, that person's notes are held and staff follow the agency's reporting procedure.

**Data the generator reads:**

> **Superseded for the build (2026-12-13):** the data contract (CONTRACT.md) defines the real table, keyed by resident\_id rather than person\_id. Use this sketch only for what the fields mean.

```sql
create table family_update_status (
  person_id uuid primary key references people(id),
  mode text check (mode in ('normal','quiet','hold')),
  set_by text check (set_by in ('system','staff')),
  reason_code text,                -- clinician_flag, urgent_alert, trend, staff
  staff_note text,                 -- what family already knows, in plain words
  family_contacted_at timestamptz, -- required to lift a hold
  resume_after date,
  updated_at timestamptz default now()
);
```

The weekly job takes the stricter of the system mode (from clinician\_flags with status new and open alerts) and any staff-set mode, then logs which mode it used next to the sent note.

## Privacy and consent

She decides who gets the update and what goes in it. The companion asks her, and it keeps asking.

- **Opt-in at setup.** On an early call the companion asks: "Your daughter Sarah would love a short weekly note about how you're doing. Would that be all right with you?" No yes, no report.
- **She picks the recipients.** Each family member is added by name, and she can remove anyone.
- **Off-the-record works.** If she says "don't tell the kids" or "between us," that memory is tagged private and never reaches the report.
- **Sensitive by default.** Health, money, conflicts and other people's private news are left out unless she says to share them.
- **She can hear it first.** As an option, the companion reads her the week's highlights on Sunday's call ("I was going to tell Sarah about your tomato plants, is that okay?") before it goes out.
- **One report for everyone.** Every recipient gets the same text, so nobody gets a private side channel.
- **Easy stop.** She can say "stop the notes" on any call, and family can unsubscribe with one tap.

If she lives with cognitive impairment and has a legal representative, consent follows their care arrangement. That is a decision for the family and her care team, not the app.

## Delivery format and cadence

One email a week, on a fixed day, with a two-line text preview for family who live on their phones.

| Choice | Default | Why |
| --- | --- | --- |
| Day and time | Sunday, 9 AM in the recipient's time zone | A calm moment, and a natural day to call |
| Channel | Email, with an optional SMS of the first line plus a link | Email holds the full note; the text reaches people who skim |
| Length | 120 to 200 words | Readable in under two minutes |
| Subject line | "Mom's week: garden talk and a call with Lily" | Specific and warm, never "Weekly report #12" |
| Quiet weeks | Still sent, shorter, honest: "A quieter week. She enjoyed..." | Silence worries families more than a short note |
| Missed calls | Noted plainly, without alarm: "We spoke on 4 of 7 days." | Families expect regular contact and notice gaps |
| Reply | Replies go to a family inbox, never to the older adult automatically | Keeps her channel calm |

A sign-off line explains what the note is: "These notes come from Mom's daily chats with her companion. They share moments, not medical information."

## How it's generated

A weekly job gathers the week's calls from Postgres, keeps only shareable material, asks the model for a draft grounded in quotes, then checks the draft before it sends.

**Data sources (the week's rows only):**

| Table | What the report uses | What it skips |
| --- | --- | --- |
| calls | Date, answered or missed, length | Audio, judge scores |
| transcripts | Her own lines, for quotes | The companion's lines |
| memories | New or revisited stories, with a share flag | Anything tagged private or sensitive |
| people | Names she mentioned and her tone about them | Contact details |
| missions | Small wins on her goals ("walked to the mailbox 3 days") | Clinical or health missions |
| family\_prefs | Recipients, name she's called (Mom, Grandma), her consent | n/a |

**Steps:**

1. Collect: pull the last 7 days for her, dropping rows tagged private, sensitive or clinical.
2. Pick moments: rank snippets by positive emotion, new topics and named people, and keep the top 10 with their call id and timestamp.
3. Draft: send only those snippets to the model with the prompt below.
4. Check: run the guardrails. A failed check redrafts once, then falls back to a simple template ("We spoke on 5 days this week. She talked about...").
5. Hold or send: if she asked to hear it first, the companion reads it on Sunday's call; otherwise it sends at 9 AM.
6. Log: store the sent text and the snippet ids it used, so every line can be traced back.

**Prompt sketch:**

```text
You write a short, warm weekly note to {recipient_names} about {her_name}, whom they call {family_name}.
Use ONLY the moments below. Each moment has an id. Every sentence you write must come from at least one moment; list the ids after it in [brackets].
Sections, in order: The week in a sentence; Moments of joy; A story she told; People on her mind; Things to talk about; A gentle note (only if a moment marked nudge_ok supports it).
Tone: like a kind neighbor who had coffee with her. Plain words. Her quotes where they fit.
Never mention health, memory, mood scores, confusion, decline, medication, or anything clinical. Never guess feelings she didn't say. If a section has no moment, leave it out.
Length: 120 to 200 words.
Moments:
{moments_json}
```

**Guardrails, checked in code after the draft:**

- Every sentence carries at least one valid moment id, and the ids are stripped before sending. A sentence with none is cut.
- Quotes must match the transcript word for word.
- A blocklist of clinical and alarming words (decline, cognitive, confused, forgot, diagnosis, worried, risk) fails the draft.
- Names must exist in the people table, so the model can't invent a grandchild.
- No private-tagged memory id may appear.
- A second, cheap model call answers one question: "Would this note alarm a family member?" A yes sends it back for a redraft.

## Sample reports

Two made-up examples: a lively week, and a quieter one that carries a gentle note.

**Sample 1: a lively week**

Subject: Mom's week: tomatoes, Lily's big news, and a song

> **The week in a sentence:** Margaret was in good spirits this week, and the garden came up on almost every call.
>
> **Moments of joy**
>
> - Her tomato plants finally have fruit. "Six little green ones, and I've named the biggest one Herbert."
> - She sang most of "Moon River" on Thursday and laughed that she still knows every word.
>
> **A story she told:** She remembered the summer of 1968, when she and your dad drove to the coast in a car with no air conditioning. They stopped at a diner where the pie was "better than anything since."
>
> **People on her mind**
>
> - Lily, and how proud she is that Lily made the swim team.
> - Her neighbor June, who brought over soup on Tuesday.
>
> **Things to talk about**
>
> - Ask how Herbert the tomato is doing.
> - Ask what kind of pie it was at that diner.
>
> We spoke on 7 of 7 days this week.

**Sample 2: a quieter week, with a gentle note**

Subject: Dad's week: a quieter one, and a ballgame

> **The week in a sentence:** A quieter week for Walter, with some good moments around the ballgame.
>
> **Moments of joy**
>
> - He watched Saturday's game and was pleased with the late home run. "Now that's baseball."
>
> **People on his mind**
>
> - You, David. He mentioned the fishing trip you two took to Lake George.
>
> **Things to talk about**
>
> - Ask him about the best fish from that trip. He has a story about it.
>
> **A gentle note:** He brought you up a few times this week. A call or a visit would likely make his day.
>
> We spoke on 4 of 7 days this week.

What the second report leaves out: the judge flagged shorter calls and lower energy. That went to the care contact, not to David.

## Hackathon build notes

> **Where these notes differ from the build (2026-12-13):** follow the data contract and the development plan's section 11.0. The family update reads the contract's tables (there is no separate memories table), takes a resident\_id rather than a user\_id, and its mode (normal, quiet or hold) comes from the contract function in db/contract.py, not from the mission updater. C-dash owns the family note and its weekly job (milestone C7).

The smallest version that demos well is one endpoint that builds this week's note from seeded calls and renders it as an email preview.

- [ ] Add a `share_level` column to memories (`share`, `private`, `sensitive`), set by the mission updater after each call.
- [ ] Add a `family_prefs` table: recipients, family name for her, consent flag, "hear it first" flag.
- [ ] Write `build_family_update(user_id, week)` with the collect, pick, draft and check steps above.
- [ ] Add the guardrail checks as plain code: moment ids, exact quotes, blocklist, known names.
- [ ] Render an HTML email preview page for the demo; real sending can wait.
- [ ] Seed a week of fake calls for one persona so the demo shows a full note in seconds.

The demo moment: show the same week twice, the clinician view with its flags and this family note, to make the point that one set of calls serves two audiences with two very different voices.

## Sources

- [Staying in Touch During COVID-19: Long-Term Care Facility Communication Strategies and Family Perceptions](https://pmc.ncbi.nlm.nih.gov/articles/PMC8754813/)
- [Family members' communication with long-term care providers and its influence on resident well-being](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9766670/) (abstract)
- [Care.com: How to stay connected with a parent in a nursing home](https://www.care.com/c/getting-updates-from-senior-care-facility/)
- [Stanford Center on Longevity: What aging parents want the kids to know](https://longevity.stanford.edu/what-aging-parents-want-the-kids-to-know/)
