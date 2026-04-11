"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { useState } from "react";
import { resumeTask } from "@/lib/api/tasks";

export function ResumeButton({ taskId }: { taskId: string }) {
  const qc = useQueryClient();
  const [note, setNote] = useState("");
  const mutation = useMutation({
    mutationFn: () => resumeTask(taskId, { note: note || undefined }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["task", taskId] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
    },
  });

  return (
    <div className="space-y-2">
      <textarea
        value={note}
        onChange={(e) => setNote(e.target.value)}
        rows={2}
        placeholder="Note (optional)…"
        className="w-full text-xs px-2 py-1.5 rounded border border-input bg-background"
      />
      <button
        type="button"
        onClick={() => mutation.mutate()}
        disabled={mutation.isPending}
        className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-md bg-primary text-primary-foreground text-xs font-medium disabled:opacity-50"
      >
        <Play className="h-3 w-3" />
        {mutation.isPending ? "Resuming…" : "Resume task"}
      </button>
      {mutation.error ? (
        <p className="text-xs text-destructive">
          {(mutation.error as Error).message}
        </p>
      ) : null}
    </div>
  );
}
