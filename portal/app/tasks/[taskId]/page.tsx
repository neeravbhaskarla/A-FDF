"use client";

import Link from "next/link";
import { ChevronLeft } from "lucide-react";
import { use } from "react";
import { BlueprintGraph } from "@/components/blueprint/blueprint-graph";
import { EventStream } from "@/components/events/event-stream";
import { TaskSidebar } from "@/components/tasks/task-sidebar";
import { useTask } from "@/lib/hooks/use-task";

export default function TaskDetailPage({
  params,
}: {
  params: Promise<{ taskId: string }>;
}) {
  const { taskId } = use(params);
  const { data: task, error, isLoading } = useTask(taskId);

  return (
    <div className="flex flex-col flex-1 min-w-0 h-screen">
      <header className="h-14 border-b border-border flex items-center px-6 gap-3 shrink-0">
        <Link
          href="/tasks"
          className="inline-flex items-center text-sm text-muted-foreground hover:text-foreground"
        >
          <ChevronLeft className="h-4 w-4" />
          Tasks
        </Link>
        <span className="text-muted-foreground">/</span>
        <h1 className="text-sm font-mono">{taskId}</h1>
      </header>

      {isLoading ? (
        <div className="p-6 text-sm text-muted-foreground">Loading task…</div>
      ) : error ? (
        <div className="p-6 text-sm text-destructive">
          Failed to load task: {(error as Error).message}
        </div>
      ) : !task ? null : (
        <div className="flex-1 grid grid-cols-[280px_minmax(0,1fr)_320px] min-h-0">
          <div className="border-r border-border min-h-0">
            <BlueprintGraph
              blueprint={task.blueprint}
              currentNode={task.current_node}
            />
          </div>
          <div className="border-r border-border min-h-0">
            <EventStream taskId={taskId} status={task.status} />
          </div>
          <div className="min-h-0">
            <TaskSidebar task={task} />
          </div>
        </div>
      )}
    </div>
  );
}
