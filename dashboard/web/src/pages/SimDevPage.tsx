import { ArrowUpRight, FlaskConical, Gauge, MessageSquareText, Radio, Scale, Terminal } from "lucide-react";
import { Link } from "react-router-dom";
import { buttonVariants } from "@/components/ui/button";
import { Rise } from "@/components/motion/Motion";
import { Card, Label } from "@/components/ui/card";
import { Table, Td } from "@/components/ui/misc";
import { LedgerSection, QuietPageD } from "@/components/variants/d/QuietPageD";
import { useMode } from "@/lib/api";
import { fmtDate, fmtInt } from "@/lib/format";

const TOOLS = [
  {
    href: "/missions",
    icon: <FlaskConical aria-hidden="true" />,
    title: "Sim missions",
    body: "Plan and inspect simulated missions, runs and goal coverage.",
  },
  {
    href: "/mission-feedback",
    icon: <MessageSquareText aria-hidden="true" />,
    title: "Mission feedback",
    body: "How nudges landed: covered, rolled over or dropped.",
  },
  {
    href: "/agreement",
    icon: <Scale aria-hidden="true" />,
    title: "Labeling & agreement",
    body: "Human labels and the judge–human agreement detail.",
  },
  {
    href: "/live",
    icon: <Radio aria-hidden="true" />,
    title: "Live call view",
    body: "Watch a call in progress and its live event feed.",
  },
  {
    href: "/trends",
    icon: <Gauge aria-hidden="true" />,
    title: "Trends (existing)",
    body: "The previous trends page, kept for continuity.",
  },
  {
    href: "/",
    icon: <Terminal aria-hidden="true" />,
    title: "Existing app home",
    body: "All original pages, including edit actions and seed tools.",
  },
];

export function SimDevPage() {
  const { envelope } = useMode();
  const overlay = envelope?.story_overlay;

  return (
    <QuietPageD
      eyebrow="Sim & dev · never beside real data"
      title="Simulation & dev tools."
      subtitle="Simulation, labeling and seed tools never sit beside real data in the redesigned dashboard. They live here, clearly labelled, and link out to the existing app."
      testId="ledger-sim-page"
      hero
    >
      <div className="vd-lgrid mt-5 lg:grid-cols-3">
        <Rise as={Card} index={0} className="p-5 sm:p-6 lg:col-span-2">
          <Label>Story overlay · this data mode</Label>
          {overlay ? (
            <>
              <p className="mt-2 font-display text-[24px] font-semibold tracking-[-0.01em] text-ink">
                {overlay.present
                  ? `${fmtInt(overlay.synthetic_calls)} synthetic calls are loaded.`
                  : "The 60-day story overlay is not loaded."}
              </p>
              <div className="mt-4">
                <Table>
                  <tbody>
                    <tr>
                      <Td className="w-[200px] text-muted">Status</Td>
                      <Td className="font-medium text-ink">{overlay.present ? "Present" : "Absent"}</Td>
                    </tr>
                    <tr>
                      <Td className="text-muted">Synthetic calls</Td>
                      <Td className="tabular">{fmtInt(overlay.synthetic_calls)}</Td>
                    </tr>
                    {overlay.synthetic_window ? (
                      <tr>
                        <Td className="text-muted">Synthetic window</Td>
                        <Td>
                          {fmtDate(overlay.synthetic_window.start, true)} – {fmtDate(overlay.synthetic_window.end, true)}
                        </Td>
                      </tr>
                    ) : null}
                    <tr>
                      <Td className="text-muted">Features version</Td>
                      <Td className="tabular">{overlay.features_version}</Td>
                    </tr>
                    <tr>
                      <Td className="text-muted">Database</Td>
                      <Td className="tabular">{envelope?.db}</Td>
                    </tr>
                  </tbody>
                </Table>
              </div>
              <p className="mt-3 max-w-[64ch] text-[13px] text-muted">
                {overlay.present
                  ? "The overlay is generated from fixed tables with a fixed random seed — no model calls, no simulation compute. Every synthetic row is fake data and never appears in sim or live mode."
                  : overlay.note || "Run scripts/seed_story.py with DATA_MODE=fake to load the 60-day story."}
              </p>
            </>
          ) : (
            <p className="mt-2 text-[14px] text-ink2">Waiting for the first API response to read the data-mode envelope…</p>
          )}
        </Rise>

        <Rise as={Card} index={1} className="flex flex-col p-5 sm:p-6">
          <Label>Seed commands</Label>
          <p className="mt-2 text-[14px] text-ink2">Run from the companion-dash folder with the repo venv:</p>
          <pre className="mt-3 overflow-x-auto rounded-xl bg-ink px-4 py-3 text-[12.5px] leading-relaxed text-paper">
{`python scripts/seed.py --reset
python scripts/seed_story.py
DATA_MODE=fake PORT=8010 \\
  python -m dashboard.app`}
          </pre>
          <p className="mt-auto pt-4 text-[12.5px] text-muted">
            No model or external API is called at runtime. Numbers come from plain code over stored rows.
          </p>
        </Rise>
      </div>

      <LedgerSection
        id="tools-heading"
        label="Existing app"
        title="Simulation & dev pages, one click out."
      >
        <div className="vd-lgrid sm:grid-cols-2 lg:grid-cols-3">
          {TOOLS.map((t, i) => (
            <Rise as="a" index={i} key={t.href} href={t.href} className="group block rounded-[12px] focus-visible:outline-2">
              <div className="vd-ltile h-full p-5">
                <div className="flex items-center justify-between">
                  <span className="flex size-9 items-center justify-center rounded-full bg-surface text-signal-strong [&_svg]:size-4">
                    {t.icon}
                  </span>
                  <ArrowUpRight aria-hidden="true" className="size-4 text-muted group-hover:text-ink" />
                </div>
                <h3 className="mt-3 font-display text-[19px] font-semibold tracking-[-0.01em] text-ink">{t.title}</h3>
                <p className="mt-1 text-[13.5px] leading-relaxed text-ink2">{t.body}</p>
              </div>
            </Rise>
          ))}
        </div>
      </LedgerSection>

      <div className="vd-lfoot">
        <Link to="/story" className={buttonVariants({ variant: "secondary", size: "sm" })}>
          Back to the Proof
        </Link>
        <span>Read-only area. Edit actions and seed tools stay in the existing app.</span>
      </div>
    </QuietPageD>
  );
}
