"use client";

import { useQuery } from "@tanstack/react-query";
import { listTasks } from "@/lib/api/tasks";
import type { TaskStatus } from "@/lib/api/types";

export function useTasks(statusFilter?: TaskStatus) {
  return useQuery({
    queryKey: ["tasks", statusFilter ?? "all"],
    queryFn: () => listTasks(statusFilter),
    refetchInterval: 3000,
  });
}
