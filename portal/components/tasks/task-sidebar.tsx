"use client";

import { ExternalLink, FolderCheck } from "lucide-react";
import type { TaskStatusResponse } from "@/lib/api/types";
import { TaskStatusBadge } from "./task-status-badge";
import { TokenUsage } from "@/components/metrics/token-usage";
import { ResumeButton } from "@/components/escalation/resume-button";
import { formatTimestamp } from "@/lib/utils";

export function TaskSidebar({ task }: { task: TaskStatusResponse }) {
  return (
    <div className="flex flex-col h-full bg-card">
      <div className="h-10 px-4 flex items-center border-b border-border shrink-0">
        <h2 className="text-xs font-semibold uppercase text-muted-foreground tracking-wide">
          Task
        </h2>
      </div>
      <div className="flex-1 overflow-y-auto p-4 space-y-5 text-sm">
        <Row label="Status">
          <TaskStatusBadge status={task.status} />
        </Row>
        <Row label="Blueprint">
          <span className="font-mono text-xs">{task.blueprint}</span>
        </Row>
        <Row label="Current node">
          <span className="font-mono text-xs">
            {task.current_node ?? "—"}
          </span>
        </Row>
        <Row label="Started">
          <span className="text-xs text-muted-foreground">
            {task.started_at ? formatTimestamp(task.started_at) : "—"}
          </span>
        </Row>
        <Row label="Completed">
          <span className="text-xs text-muted-foreground">
            {task.completed_at ? formatTimestamp(task.completed_at) : "—"}
          </span>
        </Row>
        <Row label="Events">
          <span className="font-mono text-xs">{task.events_count}</span>
        </Row>

        {task.pr_url ? (
          <div className="pt-2 border-t border-border">
            <a
              href={task.pr_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 text-xs text-primary hover:underline"
            >
              <ExternalLink className="h-3 w-3" />
              View pull request
            </a>
          </div>
        ) : null}

        {task.local_delivery_path ? (
          <div className="pt-2 border-t border-border space-y-1">
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
              <FolderCheck className="h-3 w-3" />
              Delivered to local folder
            </div>
            <p className="font-mono text-[11px] break-all text-muted-foreground">
              {task.local_delivery_path}
            </p>
          </div>
        ) : null}

        {task.status === "escalated" ? (
          <div className="pt-2 border-t border-border space-y-2">
            <p className="text-xs font-semibold text-red-700">Escalation</p>
            {task.escalation_reason ? (
              <p className="text-xs text-red-900 bg-red-50 border border-red-200 px-2 py-1.5 rounded">
                {task.escalation_reason}
              </p>
            ) : null}
            <ResumeButton taskId={task.task_id} />
          </div>
        ) : null}

        <div className="pt-2 border-t border-border">
          <p className="text-xs font-semibold text-muted-foreground mb-2">
            Token usage
          </p>
          <TokenUsage usage={task.token_usage} />
        </div>
      </div>
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-xs text-muted-foreground">{label}</span>
      {children}
    </div>
  );
}
