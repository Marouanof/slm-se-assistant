import { useEffect, useRef, useState } from "react";

export interface SseState {
  events: unknown[];
  done: boolean;
  error: string | null;
}

/**
 * Subscribe to a server-sent-events endpoint. Returns accumulated events.
 * Pass `null` as the path to stay disconnected.
 */
export function useSSE(path: string | null): SseState {
  const [events, setEvents] = useState<unknown[]>([]);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    if (!path) {
      setEvents([]);
      setDone(false);
      setError(null);
      return;
    }
    setEvents([]);
    setDone(false);
    setError(null);

    const source = new EventSource(path);
    sourceRef.current = source;

    source.onmessage = (event) => {
      if (event.data === "[DONE]") {
        setDone(true);
        source.close();
        return;
      }
      try {
        setEvents((prev) => [...prev, JSON.parse(event.data)]);
      } catch {
        setEvents((prev) => [...prev, event.data]);
      }
    };
    source.onerror = () => {
      setError("stream closed");
      source.close();
    };

    return () => {
      source.close();
      sourceRef.current = null;
    };
  }, [path]);

  return { events, done, error };
}
