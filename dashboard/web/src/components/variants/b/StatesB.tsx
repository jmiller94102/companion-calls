/** Variant B's warm-paper loading / error / empty states. No pulsing except the live dot. */

export function VbLoading() {
  return (
    <div className="vb-state" role="status" aria-live="polite">
      <span className="sr-only">Loading today's check-in…</span>
      <div className="vb-skeleton" aria-hidden="true">
        <span />
        <span />
        <span />
      </div>
    </div>
  );
}

export function VbError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="vb-state" role="alert">
      <h2 className="vb-state-title">Could not load today's check-in</h2>
      <p className="vb-state-body">{message}</p>
      <button type="button" className="vb-retry" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}

export function VbEmpty() {
  return (
    <div className="vb-state">
      <h2 className="vb-state-title">No check-in data for today yet</h2>
      <p className="vb-state-body">
        Today's call schedule has not been recorded in this data mode. Once the morning round is
        scheduled, completed calls and anyone not reached will appear here.
      </p>
    </div>
  );
}
