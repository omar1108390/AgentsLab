import { useCallback, useEffect, useReducer } from "react";
import { api } from "../api/client";
import { applyEvent, EVENT_NAMES, initialLive, type LiveState } from "./runEvents";

type Action = { name: string; data: unknown } | { name: "__connected"; data: boolean };

function reducer(state: LiveState, action: Action): LiveState {
  if (action.name === "__connected") return { ...state, connected: action.data as boolean };
  return applyEvent(state, action.name, action.data);
}

/**
 * Live progress of a source over Server-Sent Events.
 * The browser's EventSource reconnects by itself; the backend then sends a fresh `status`
 * event first, so no state is lost.
 */
export function useRunEvents(sourceId: number) {
  const [state, dispatch] = useReducer(reducer, undefined, initialLive);

  useEffect(() => {
    let es: EventSource | null = null;
    let cancelled = false;
    const open = () => {
      if (cancelled) return;
      es = new EventSource(api.eventsUrl(sourceId));
      es.onopen = () => dispatch({ name: "__connected", data: true });
      es.onerror = () => dispatch({ name: "__connected", data: false });
      for (const name of EVENT_NAMES) {
        es.addEventListener(name, (e: MessageEvent) => {
          try {
            dispatch({ name, data: JSON.parse(e.data) });
          } catch {
            /* ignore malformed */
          }
        });
      }
    };
    // A stream opened before the page's load event keeps the page "loading" forever
    // (endless tab spinner): open it once the page has loaded.
    if (document.readyState === "complete") open();
    else window.addEventListener("load", open, { once: true });
    return () => {
      cancelled = true;
      window.removeEventListener("load", open);
      es?.close();
    };
  }, [sourceId]);

  /** Apply an event locally (e.g. RUN_QUEUED right after clicking Analyze). */
  const local = useCallback((name: string, data: unknown) => dispatch({ name, data }), []);
  return { live: state, local };
}
