"use client";

import Link from "next/link";
import { useTasks } from "@/lib/hooks/use-tasks";
import type { TaskStatus } from "@/lib/api/types";
import { TaskStatusBadge } from "./task-status-badge";
import { formatRelative } from "@/lib/utils";

export function TaskList({ statusFilter }: { statusFilter?: TaskStatus }) {
  const { data, isLoading, error } = useTasks(statusFilter);

  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading tasks…</p>;
  }
  if (error) {
    return (
      <p className="text-sm text-destructive">
        Failed to load tasks — is the gateway running on port 8000?
      </p>
    );
  }
  if (!data || data.tasks.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        No tasks yet. Submit one to get started.
      </p>
    );
  }

  return (
    <div className="border border-border rounded-lg overflow-hidden">
      <table className="w-full text-sm">
        <thead className="bg-muted/50 text-muted-foreground text-xs uppercase">
          <tr>
            <th className="text-left px-4 py-2 font-medium">Task ID</th>
            <th className="text-left px-4 py-2 font-medium">Blueprint</th>
            <th className="text-left px-4 py-2 font-medium">Status</th>
            <th className="text-left px-4 py-2 font-medium">Created</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {data.tasks.map((t) => (
            <tr key={t.task_id} className="hover:bg-muted/30">
              <td className="px-4 py-2">
                <Link
                  href={`/tasks/${t.task_id}`}
                  className="font-mono text-xs text-primary hover:underline"
                >
                  {t.task_id}
                </Link>
              </td>
              <td className="px-4 py-2 text-xs">{t.blueprint}</td>
              <td className="px-4 py-2">
                <TaskStatusBadge status={t.status} />
              </td>
              <td className="px-4 py-2 text-xs text-muted-foreground">
                {formatRelative(t.created_at)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
