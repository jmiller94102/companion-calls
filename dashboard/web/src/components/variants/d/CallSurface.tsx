import { useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { isLiveCall, type DemoCallHandle } from "@/lib/demoCall";
import { CallToast } from "./CallToast";
import { RealCallOverlay } from "./RealCallOverlay";

/**
 * Renders whichever call surface the POST chose: a real call (mode "live" with live.page_url)
 * opens the centered RealCallOverlay hosting the live call page; anything else (simulated
 * cohort call, older backend without the live block) opens the existing CallToast.
 */
export function CallSurface({ demo }: { demo: DemoCallHandle }) {
  const navigate = useNavigate();
  const onViewTranscript = useCallback(() => {
    const id = demo.call?.call_id;
    if (!id) return;
    demo.dismiss();
    navigate(`/calls/${encodeURIComponent(id)}`);
  }, [demo.call, demo.dismiss, navigate]);
  const onOpenResident = useCallback(() => {
    const id = demo.call?.resident?.id;
    if (!id) return;
    demo.dismiss();
    navigate(`/everyone/${encodeURIComponent(id)}`);
  }, [demo.call, demo.dismiss, navigate]);
  const call = demo.call;
  if (!call) return null;
  if (isLiveCall(call)) {
    return (
      <RealCallOverlay call={call} onEnd={demo.cancel} onDismiss={demo.dismiss} onViewTranscript={onViewTranscript} />
    );
  }
  return (
    <CallToast
      call={call}
      onCancel={demo.cancel}
      onFinishNow={demo.finishNow}
      onDismiss={demo.dismiss}
      onViewTranscript={onViewTranscript}
      onOpenResident={onOpenResident}
    />
  );
}
