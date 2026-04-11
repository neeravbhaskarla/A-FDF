"use client";

import { useEffect, useRef } from "react";
import { Loader2 } from "lucide-react";
import { useEventStream } from "@/lib/hooks/use-event-stream";
import type { TaskStatus } from "@/lib/api/types";
import { EventRow } from "./event-row";

export function EventStream({
  taskId,
  status,
}: {
  taskId: string;
  status: TaskStatus | undefined;
}) {
  const { events, error, isPolling } = useEventStream(taskId, status);
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottomRef = useRef(true);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el || !stickToBottomRef.current) return;
    el.scrollTop = el.scrollHeight;
  }, [events.length]);

  const onScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const distance = el.scrollHeight - el.scrollTop - el.clientHeight;
    stickToBottomRef.current = distance < 80;
  };

  return (
    <div className="flex flex-col h-full bg-card">
      <div className="h-10 px-4 flex items-center justify-between border-b border-border shrink-0">
        <h2 className="text-xs font-semibold uppercase text-muted-foreground tracking-wide">
          Event stream
        </h2>
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          {isPolling ? (
            <>
              <Loader2 className="h-3 w-3 animate-spin" />
              <span>live</span>
            </>
          ) : (
            <span>paused</span>
          )}
          <span>· {events.length} events</span>
        </div>
      </div>
      <div ref={scrollRef} onScroll={onScroll} className="flex-1 overflow-y-auto">
        {error ? (
          <p className="p-4 text-sm text-destructive">
            Failed to load events: {error.message}
          </p>
        ) : events.length === 0 ? (
          <p className="p-4 text-sm text-muted-foreground">
            Waiting for the first event…
          </p>
        ) : (
          events.map((e) => <EventRow key={e.seq} event={e} />)
        )}
      </div>
    </div>
  );
}
