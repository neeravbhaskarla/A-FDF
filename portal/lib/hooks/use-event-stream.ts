"use client";

import { useEffect, useRef, useState } from "react";
import { getEvents } from "@/lib/api/events";
import type { EventEnvelope, TaskStatus } from "@/lib/api/types";
import { TERMINAL_STATUSES } from "@/lib/api/types";

interface UseEventStreamResult {
  events: EventEnvelope[];
  error: Error | null;
  isPolling: boolean;
}

// Incrementally polls GET /tasks/{id}/events?since_seq=lastSeq every second.
// Stops once the task reaches a terminal status. Kept as a custom hook (not
// TanStack Query) so we own the append semantics — Query would overwrite the
// cached list on each refetch.
export function useEventStream(
  taskId: string,
  taskStatus: TaskStatus | undefined,
  intervalMs = 1000,
): UseEventStreamResult {
  const [events, setEvents] = useState<EventEnvelope[]>([]);
  const [error, setError] = useState<Error | null>(null);
  const nextSeqRef = useRef(0);
  const terminal = taskStatus ? TERMINAL_STATUSES.includes(taskStatus) : false;

  useEffect(() => {
    nextSeqRef.current = 0;
    setEvents([]);
    setError(null);
  }, [taskId]);

  useEffect(() => {
    let cancelled = false;

    const tick = async () => {
      try {
        const res = await getEvents(taskId, nextSeqRef.current);
        if (cancelled) return;
        if (res.events.length > 0) {
          setEvents((prev) => [...prev, ...res.events]);
          nextSeqRef.current = res.next_seq;
        }
      } catch (e) {
        if (!cancelled) setError(e as Error);
      }
    };

    tick();
    if (terminal) return () => { cancelled = true; };

    const id = setInterval(tick, intervalMs);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [taskId, terminal, intervalMs]);

  return { events, error, isPolling: !terminal };
}
