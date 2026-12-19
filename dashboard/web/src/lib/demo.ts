import type { PortfolioResponse, ResidentResponse, ResidentsResponse, StoryResponse } from "./types";

export interface DemoIds {
  /** The pilot household's healthy contrast resident (step 4: a call in her words). */
  healthyResidentId: string | null;
  /** The pilot household's clinician flag (step 5: how the decline was caught). */
  flagId: string | null;
  /** The first person on Today's "Needs attention today" list (step 3: one person, and why). */
  attentionResidentId: string | null;
}

/**
 * What the live pilot has instead of the demo cohort: real households and real saved calls.
 * Resolved from GET /api/v2/residents and GET /api/v2/residents/{id} while the demo is active
 * in a non-fake data mode; every field is null when the live pilot has nothing to show yet.
 */
export interface LiveDemoTargets {
  /** Step 3: the person the companion has raised the most open alerts about. */
  personId: string | null;
  /** Step 4: a resident whose saved call has a transcript, and that call's id. */
  transcriptResidentId: string | null;
  transcriptCallId: string | null;
}

export const NO_LIVE_TARGETS: LiveDemoTargets = {
  personId: null,
  transcriptResidentId: null,
  transcriptCallId: null,
};

export interface DemoStep {
  n: number;
  title: string;
  /** The demo-cohort copy (the approved wording). */
  body: string;
  /**
   * Where this step lives. `ids` is resolved from /api/v2/story (pilot household) and
   * /api/v2/portfolio (community) while the demo is active; every step has a fallback that
   * still renders when an id is missing (for example in live mode with no cohort data).
   */
  path: (ids: DemoIds) => string;
  /** Live-pilot copy: what is on screen in a non-fake data mode (real households, no cohort). */
  liveBody?: (targets: LiveDemoTargets) => string;
  /** Live-pilot destination for this step. */
  livePath?: (targets: LiveDemoTargets) => string;
}

export const DEMO_STEPS: DemoStep[] = [
  {
    n: 1,
    title: "The morning picture",
    body:
      "This is the product a community director opens at 10:30: 76 of 100 calls done, minutes " +
      "in conversation this week, who needs attention today, and where else the week stands. " +
      "Engagement is the product; the clinical flag is the byproduct.",
    path: () => "/today?demo=1",
    liveBody: () =>
      "This is the product a community director opens at 10:30: today's calls so far, minutes " +
      "in conversation this week, and who needs attention today. Engagement is the product; " +
      "the clinical flag is the byproduct.",
  },
  {
    n: 2,
    title: "What the companion raises",
    body:
      "Urgent alerts page a person first; soft concerns wait for a human. Each one carries the " +
      "suggested opener. Every alert here also appears on Today, against the person it concerns.",
    path: () => "/alerts?demo=2",
  },
  {
    n: 3,
    title: "One person, and why",
    body:
      "Exceptions are a short list, not a hundred rows. Open one person: why she is in this " +
      "band, and this week against last week.",
    path: (ids) =>
      ids.attentionResidentId ? `/everyone/${ids.attentionResidentId}?demo=3` : "/everyone?demo=3",
    liveBody: (t) =>
      t.personId
        ? "Exceptions are a short list, not a hundred rows. In this live pilot, open the person " +
          "the companion has raised the most alerts about: each alert with what was said, and " +
          "what the calls noticed."
        : "Exceptions are a short list, not a hundred rows. In this live pilot, open the " +
          "residents list: each person, their calls and their week.",
    livePath: (t) => (t.personId ? `/residents/${t.personId}?demo=3&open=alerts-heading` : "/residents?demo=3"),
  },
  {
    n: 4,
    title: "A call, in her words",
    body:
      "The pilot household — four residents over 60 days — is the evidence. Replay a call, see " +
      "the voice insights and the memory checks: three of four passed, and the one miss is " +
      "shown, not hidden.",
    path: (ids) =>
      ids.healthyResidentId
        ? `/residents/${ids.healthyResidentId}?demo=4&open=transcript`
        : "/residents?demo=4",
    liveBody: (t) =>
      t.transcriptResidentId
        ? "In this live pilot this is a real saved call, in the resident's own words: replay the " +
          "messages, with the voice insights and the memory checks beside it. The 60-day pilot " +
          "household story is the demo cohort's evidence."
        : "No saved call transcript yet in this live pilot. Once a call has been recorded it " +
          "opens here; for now, the pilot household lists who is here and the calls so far.",
    livePath: (t) =>
      t.transcriptResidentId
        ? `/residents/${t.transcriptResidentId}?demo=4&open=transcript${
            t.transcriptCallId ? `&call_id=${encodeURIComponent(t.transcriptCallId)}` : ""
          }`
        : "/residents?demo=4",
  },
  {
    n: 5,
    title: "The decline, caught early",
    body:
      "Over 60 days, Charlie's long pauses, repeated stories, speech rate and reply delay " +
      "drifted past her own baseline two weeks running. Each chart is the evidence, recomputed " +
      "from the same calls. Research prototype, not a diagnosis.",
    path: (ids) => (ids.flagId ? `/flags/${ids.flagId}?demo=5` : "/alerts?demo=5"),
    liveBody: () =>
      "No clinician flag has been raised in this live pilot yet: the rule waits for two weeks " +
      "of calls in a row before it raises one. What the companion has raised so far is the " +
      "alert list — each alert names the person and quotes what was said. Research prototype, " +
      "not a diagnosis.",
  },
  {
    n: 6,
    title: "What it is worth",
    body:
      "Minutes in conversation, check-ins, staff hours saved, residents kept, engagement — the " +
      "numbers a director reads aloud in a budget meeting, and how they are counted.",
    path: () => "/value?demo=6",
    liveBody: () =>
      "Minutes in conversation, check-ins, staff hours saved, residents kept, engagement — the " +
      "numbers a director reads aloud in a budget meeting. In this live pilot the week's value " +
      "summary is not filled in yet; the demo cohort shows how it reads once a week of calls is in.",
  },
  {
    n: 7,
    title: "The receipts",
    body:
      "An independent judge — a different model family — scored 25 calls. Two people labelled " +
      "10 of them, and the agreement is κ 0.75 against a 0.60 target, with one disagreement " +
      "shown in full.",
    path: () => "/analytics?demo=7#agreement",
    liveBody: () =>
      "An independent judge — a different model family — scores the calls, and two people " +
      "label a sample so the agreement can be measured against a 0.60 target. In this live " +
      "pilot not enough calls are labelled yet, so the agreement is not computed: the page " +
      "shows the judge's scores and what is still missing.",
  },
];

export const DEMO_TOTAL = DEMO_STEPS.length;

/** Ids from the two sources; either may be null or partial (live mode has no cohort). */
export function demoIds(story: StoryResponse | null, portfolio: PortfolioResponse | null): DemoIds {
  const healthyResidentId = story?.story_card?.healthy?.resident_id ?? null;
  const flagId =
    story?.story_card?.declining?.flag_moment?.flag_id ??
    story?.needs_a_person?.flags?.[0]?.flag_id ??
    null;
  const attentionResidentId =
    portfolio?.attention?.[0]?.resident_id ??
    portfolio?.today?.not_reached?.[0]?.resident_id ??
    null;
  return { healthyResidentId, flagId, attentionResidentId };
}

export function demoIdsFromStory(story: StoryResponse | null): DemoIds {
  return demoIds(story, null);
}

export function parseDemoStep(raw: string | null): number | null {
  if (!raw) return null;
  const n = Number(raw);
  if (!Number.isInteger(n) || n < 1 || n > DEMO_TOTAL) return null;
  return n;
}

/** The live pilot has real households instead of the 100-resident demo cohort. */
export function isLiveMode(story: StoryResponse | null): boolean {
  const mode = story?.data_mode;
  return mode != null && mode !== "fake";
}

/** Step 3's live target: the resident with the most open alerts (ties: most calls answered). */
export function pickLivePerson(residents: ResidentsResponse | null): string | null {
  const ranked = [...(residents?.residents ?? [])].sort(
    (a, b) => (b.open_alerts ?? 0) - (a.open_alerts ?? 0) || (b.calls_answered ?? 0) - (a.calls_answered ?? 0),
  );
  const top = ranked[0];
  if (!top) return null;
  return (top.open_alerts ?? 0) > 0 || (top.calls_answered ?? 0) > 0 ? top.resident_id : null;
}

/** Step 4's live search order: residents who have answered a call, most answered first. */
export function transcriptCandidates(residents: ResidentsResponse | null): string[] {
  return [...(residents?.residents ?? [])]
    .filter((r) => (r.calls_answered ?? 0) > 0)
    .sort((a, b) => (b.calls_answered ?? 0) - (a.calls_answered ?? 0))
    .map((r) => r.resident_id);
}

/** The saved call id when this resident's detail carries a transcript with at least one turn. */
export function transcriptCallOf(detail: ResidentResponse | null): string | null {
  const t = detail?.transcript;
  return t && Array.isArray(t.turns) && t.turns.length > 0 && t.call_id ? t.call_id : null;
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T | null> {
  try {
    const res = await fetch(path, { signal, headers: { Accept: "application/json" } });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

/**
 * Resolve the live pilot's demo targets from the live households. Never throws: a missing
 * endpoint, an empty list or an aborted request resolves to the fallbacks (nulls).
 */
export async function resolveLiveTargets(signal?: AbortSignal): Promise<LiveDemoTargets> {
  const residents = await getJson<ResidentsResponse>("/api/v2/residents", signal);
  if (!residents || signal?.aborted) return NO_LIVE_TARGETS;
  const personId = pickLivePerson(residents);
  for (const id of transcriptCandidates(residents)) {
    if (signal?.aborted) break;
    const detail = await getJson<ResidentResponse>(`/api/v2/residents/${encodeURIComponent(id)}`, signal);
    const callId = transcriptCallOf(detail);
    if (callId) return { personId, transcriptResidentId: id, transcriptCallId: callId };
  }
  return { personId, transcriptResidentId: null, transcriptCallId: null };
}

export interface DemoStepView {
  n: number;
  title: string;
  body: string;
  path: string;
}

/**
 * One step as it reads in this data mode: the approved demo-cohort copy in fake mode, and the
 * live-pilot copy and destination (real households, real saved calls) in live or sim mode.
 */
export function demoStepView(
  n: number,
  ids: DemoIds,
  live: boolean,
  targets: LiveDemoTargets = NO_LIVE_TARGETS,
): DemoStepView {
  const step = DEMO_STEPS[n - 1];
  if (!step) return { n, title: "", body: "", path: "/today" };
  if (live && step.liveBody) {
    return { n, title: step.title, body: step.liveBody(targets), path: step.livePath ? step.livePath(targets) : step.path(ids) };
  }
  return { n, title: step.title, body: step.body, path: step.path(ids) };
}
