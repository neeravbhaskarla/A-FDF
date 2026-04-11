import Link from "next/link";
import { Plus } from "lucide-react";
import { TaskList } from "@/components/tasks/task-list";

export default function TasksPage() {
  return (
    <div className="flex flex-col flex-1 min-w-0">
      <header className="h-14 border-b border-border flex items-center justify-between px-6">
        <h1 className="text-lg font-semibold">Tasks</h1>
        <Link
          href="/tasks/new"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-primary text-primary-foreground text-sm font-medium hover:opacity-90"
        >
          <Plus className="h-4 w-4" />
          New task
        </Link>
      </header>
      <div className="flex-1 p-6 overflow-auto">
        <TaskList />
      </div>
    </div>
  );
}
