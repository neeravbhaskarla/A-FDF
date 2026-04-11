import { apiFetch } from "./client";
import type { EventsResponse } from "./types";

export function getEvents(
  taskId: string,
  sinceSeq: number,
  limit = 500,
): Promise<EventsResponse> {
  return apiFetch<EventsResponse>(`/tasks/${taskId}/events`, {
    query: { since_seq: sinceSeq, limit },
  });
}
