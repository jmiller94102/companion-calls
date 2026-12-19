import { SlideIn } from "@/components/motion/Motion";
import { cn } from "@/lib/utils";

/**
 * One message in a Quiet Ledger transcript thread (the CallToast and the /calls/:callId
 * page): speaker label in small uppercase muted text above a rounded-14 bubble, companion
 * on the left (wash bubble), resident on the right (signal-soft bubble). New bubbles slide
 * in gently (200 ms ease-ui); under reduced motion they appear without animation.
 */
export function MessageBubble({
  speaker,
  label,
  text,
  time,
  index = 0,
  testId = "vd-msg",
}: {
  speaker: string;
  /** "Companion" or the resident's first name. */
  label: string;
  text: string;
  /** Optional timestamp ("02:14") from the turn's at_ms. */
  time?: string | null;
  index?: number;
  testId?: string;
}) {
  const side = speaker === "resident" ? "resident" : "companion";
  return (
    <SlideIn
      as="li"
      delay={0}
      index={index}
      className={cn("vd-msg", `vd-msg--${side}`)}
      data-testid={testId}
      data-speaker={side}
    >
      <div className="vd-msg-meta">
        <span className="vd-msg-label">{label}</span>
        {time ? <span className="vd-msg-time">{time}</span> : null}
      </div>
      <p className="vd-msg-bubble">{text}</p>
    </SlideIn>
  );
}
