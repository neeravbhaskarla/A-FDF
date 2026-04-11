import Link from "next/link";
import { ChevronLeft } from "lucide-react";
import { TaskSubmitForm } from "@/components/tasks/task-submit-form";

export default function NewTaskPage() {
  return (
    <div className="flex flex-col flex-1 min-w-0">
      <header className="h-14 border-b border-border flex items-center px-6 gap-3">
        <Link
          href="/tasks"
          className="inline-flex items-center text-sm text-muted-foreground hover:text-foreground"
        >
          <ChevronLeft className="h-4 w-4" />
          Tasks
        </Link>
        <span className="text-muted-foreground">/</span>
        <h1 className="text-lg font-semibold">New task</h1>
      </header>
      <div className="flex-1 p-6 overflow-auto">
        <TaskSubmitForm />
      </div>
    </div>
  );
}
