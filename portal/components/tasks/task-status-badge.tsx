import type { TaskStatus } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const STYLES: Record<TaskStatus, string> = {
  pending: "bg-slate-100 text-slate-700 border-slate-200",
  running: "bg-blue-50 text-blue-700 border-blue-200",
  awaiting_review: "bg-amber-50 text-amber-800 border-amber-200",
  completed: "bg-emerald-50 text-emerald-700 border-emerald-200",
  escalated: "bg-red-50 text-red-700 border-red-200",
  failed: "bg-red-100 text-red-800 border-red-300",
  cancelled: "bg-slate-100 text-slate-500 border-slate-200",
};

export function TaskStatusBadge({ status }: { status: TaskStatus }) {
  return (
    <span
      className={cn(
        "inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border",
        STYLES[status],
      )}
    >
      {status.replace("_", " ")}
    </span>
  );
}
