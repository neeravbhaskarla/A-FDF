"use client";

import { useQuery } from "@tanstack/react-query";
import { getTask } from "@/lib/api/tasks";
import { TERMINAL_STATUSES } from "@/lib/api/types";

export function useTask(taskId: string) {
  return useQuery({
    queryKey: ["task", taskId],
    queryFn: () => getTask(taskId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (!status) return 2000;
      return TERMINAL_STATUSES.includes(status) ? false : 2000;
    },
  });
}
