import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { ApiErrorBody, Envelope } from "./types";

/** The latest envelope seen from any /api/v2 response — the banner reads the mode from it. */
export interface ModeState {
  envelope: Envelope | null;
  note: (env: Partial<Envelope>) => void;
}

export const ModeContext = createContext<ModeState>({ envelope: null, note: () => {} });

export function useMode(): ModeState {
  return useContext(ModeContext);
}

export type ApiState<T> =
  | { status: "loading"; data: null; error: null }
  | { status: "error"; data: null; error: string; httpStatus: number | null }
  | { status: "ready"; data: T; error: null };

export interface ApiResult<T> {
  state: ApiState<T>;
  reload: () => void;
}

/**
 * GET a /api/v2 path. Aborts the previous request on path change or unmount, reports the
 * envelope to the data-mode banner, and never throws: callers render the three states.
 */
export function useApi<T extends Partial<Envelope>>(path: string | null): ApiResult<T> {
  const { note } = useMode();
  const [state, setState] = useState<ApiState<T>>({ status: "loading", data: null, error: null });
  const [nonce, setNonce] = useState(0);
  const noteRef = useRef(note);
  noteRef.current = note;
  const lastPathRef = useRef<string | null>(null);

  useEffect(() => {
    if (!path) {
      lastPathRef.current = null;
      setState({ status: "loading", data: null, error: null });
      return;
    }
    const controller = new AbortController();
    let alive = true;
    // A reload of the same path keeps the data already on screen (no skeleton flash, no
    // replayed entrance); a new path starts from loading.
    const samePath = lastPathRef.current === path;
    lastPathRef.current = path;
    setState((prev) => (samePath && prev.status === "ready" ? prev : { status: "loading", data: null, error: null }));
    fetch(path, { signal: controller.signal, headers: { Accept: "application/json" } })
      .then(async (res) => {
        let body: unknown = null;
        try {
          body = await res.json();
        } catch {
          body = null;
        }
        if (!alive) return;
        if (!res.ok) {
          const err = (body ?? {}) as ApiErrorBody;
          if (err.data_mode) noteRef.current({ data_mode: err.data_mode, sources: err.sources });
          const detail = err.detail || "That did not work. Try again shortly.";
          setState({ status: "error", data: null, error: detail, httpStatus: res.status });
          return;
        }
        const data = body as T;
        if (data && typeof data === "object" && "data_mode" in data) {
          noteRef.current({
            data_mode: data.data_mode,
            sources: data.sources,
            db: data.db,
            as_of: data.as_of,
            as_of_rule: data.as_of_rule,
            story_overlay: data.story_overlay,
          });
        }
        setState({ status: "ready", data, error: null });
      })
      .catch((e: unknown) => {
        if (!alive || (e instanceof DOMException && e.name === "AbortError")) return;
        setState({
          status: "error",
          data: null,
          error: "Could not reach the dashboard API. Check that the server is running and try again.",
          httpStatus: null,
        });
      });
    return () => {
      alive = false;
      controller.abort();
    };
  }, [path, nonce]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  return { state, reload };
}
