"use client";

import Link from "next/link";
import { AlertTriangle, ExternalLink } from "lucide-react";
import { useTasks } from "@/lib/hooks/use-tasks";
import { formatRelative } from "@/lib/utils";

export default function EscalationsPage() {
  const { data, isLoading } = useTasks("escalated");

  return (
    <div className="flex flex-col flex-1 min-w-0">
      <header className="h-14 border-b border-border flex items-center px-6">
        <AlertTriangle className="h-4 w-4 mr-2 text-amber-600" />
        <h1 className="text-lg font-semibold">Escalations</h1>
      </header>
      <div className="flex-1 p-6 overflow-auto">
        {isLoading ? (
          <p className="text-sm text-muted-foreground">Loading…</p>
        ) : !data || data.tasks.length === 0 ? (
          <div className="border border-dashed border-border rounded-lg p-8 text-center">
            <p className="text-sm text-muted-foreground">
              No escalated tasks. Everything is running cleanly.
            </p>
          </div>
        ) : (
          <div className="space-y-3 max-w-3xl">
            {data.tasks.map((t) => (
              <div
                key={t.task_id}
                className="border border-red-200 bg-red-50/40 rounded-lg p-4 flex items-start justify-between gap-4"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="font-mono text-xs text-red-900">{t.task_id}</span>
                    <span className="text-xs text-muted-foreground">
                      · {t.blueprint}
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Escalated {formatRelative(t.created_at)}
                  </p>
                </div>
                <Link
                  href={`/tasks/${t.task_id}`}
                  className="inline-flex items-center gap-1 text-xs text-primary hover:underline shrink-0"
                >
                  Inspect
                  <ExternalLink className="h-3 w-3" />
                </Link>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
