import { describe, expect, it } from "vitest";
import { callState, flaggedCallIds, MiniRhythm } from "@/components/charts/RhythmStrip";
import { render, screen } from "@testing-library/react";

describe("conversation rhythm classification", () => {
  it("classifies calls from stored status, duration and alert/judge marks", () => {
    expect(callState({ status: "completed", duration_s: 496 }, false)).toBe("answered");
    expect(callState({ status: "completed", duration_s: 200 }, false)).toBe("short");
    expect(callState({ status: "completed", duration_s: 240 }, false)).toBe("answered");
    expect(callState({ status: "missed", duration_s: null }, false)).toBe("missed");
    expect(callState({ status: "dropped", duration_s: 30 }, false)).toBe("missed");
    expect(callState({ status: "completed", duration_s: 496 }, true)).toBe("flagged");
    expect(callState({ status: "completed", duration_s: 200 }, true)).toBe("flagged");
  });

  it("treats alerts on a call and judge watch/urgent marks as flagged", () => {
    const ids = flaggedCallIds({
      alerts: [{ call_id: "c306" }, { call_id: null }],
      judge_scores: [
        { call_id: "c306", risk_level: "watch", needs_human: false },
        { call_id: "c307", risk_level: "none", needs_human: false },
        { call_id: "c405", risk_level: "none", needs_human: true },
      ],
    });
    expect([...ids].sort()).toEqual(["c306", "c405"]);
  });

  it("renders a 7-day mini strip newest day last with an accessible summary", () => {
    const calls = [
      { call_id: "a", scheduled_at: "2026-12-06T18:00:00+00:00", status: "completed", duration_s: 496, minutes: 8.3 },
      { call_id: "b", scheduled_at: "2026-12-05T18:00:00+00:00", status: "completed", duration_s: 300, minutes: 5 },
      { call_id: "c", scheduled_at: "2026-12-04T18:00:00+00:00", status: "missed", duration_s: null, minutes: null },
      { call_id: "d", scheduled_at: "2026-12-03T18:00:00+00:00", status: "completed", duration_s: 180, minutes: 3 },
    ];
    render(<MiniRhythm calls={calls} flagged={new Set(["b"])} asOf="2026-12-06T19:00:00+00:00" days={7} />);
    expect(screen.getByRole("img", { name: /Last 7 days:/ })).toBeInTheDocument();
  });
});
