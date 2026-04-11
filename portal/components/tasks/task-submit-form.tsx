"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { createTask } from "@/lib/api/tasks";
import type { BlueprintName, DeliveryMode, TaskCreateRequest } from "@/lib/api/types";
import { useBlueprints } from "@/lib/hooks/use-blueprints";

export function TaskSubmitForm() {
  const router = useRouter();
  const { data: blueprints } = useBlueprints();

  const [description, setDescription] = useState("");
  const [repoPath, setRepoPath] = useState("");
  const [branch, setBranch] = useState("main");
  const [blueprint, setBlueprint] = useState<BlueprintName>("bug_fix");
  const [metadataText, setMetadataText] = useState("{}");
  const [metadataError, setMetadataError] = useState<string | null>(null);
  const [deliveryMode, setDeliveryMode] = useState<DeliveryMode>("pr");
  const [deliveryDestination, setDeliveryDestination] = useState("");
  const [deliveryOverwrite, setDeliveryOverwrite] = useState(false);
  const [deliveryError, setDeliveryError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: (body: TaskCreateRequest) => createTask(body),
    onSuccess: (res) => {
      // router.push can reject with a navigation-abort Event when the
      // component unmounts mid-transition; swallow it so it doesn't
      // surface as an unhandled rejection in the Next dev overlay.
      Promise.resolve(router.push(`/tasks/${res.task_id}`)).catch(() => {});
    },
    onError: (err) => {
      console.error("createTask failed", err);
    },
  });

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    let metadata: Record<string, unknown> = {};
    if (metadataText.trim()) {
      try {
        metadata = JSON.parse(metadataText);
      } catch {
        setMetadataError("Metadata must be valid JSON");
        return;
      }
    }
    setMetadataError(null);

    if (deliveryMode === "local_folder" && !deliveryDestination.trim()) {
      setDeliveryError("Destination is required for local folder delivery");
      return;
    }
    setDeliveryError(null);

    mutation.mutate({
      description,
      repo_path: repoPath,
      branch,
      blueprint,
      metadata,
      delivery:
        deliveryMode === "local_folder"
          ? {
              mode: "local_folder",
              destination: deliveryDestination.trim(),
              overwrite: deliveryOverwrite,
            }
          : { mode: "pr" },
    });
  };

  return (
    <form onSubmit={onSubmit} className="max-w-2xl space-y-5">
      <Field label="Description" hint="Natural-language task — what should the agent do?">
        <textarea
          required
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          rows={4}
          className="w-full px-3 py-2 rounded-md border border-input bg-background text-sm"
          placeholder="Fix the off-by-one in payment retry logic…"
        />
      </Field>

      <Field label="Blueprint">
        <select
          value={blueprint}
          onChange={(e) => setBlueprint(e.target.value as BlueprintName)}
          className="w-full px-3 py-2 rounded-md border border-input bg-background text-sm"
        >
          {(blueprints?.blueprints ?? []).map((b) => (
            <option key={b.name} value={b.name}>
              {b.name} — {b.description}
            </option>
          ))}
        </select>
      </Field>

      <div className="grid grid-cols-2 gap-4">
        <Field label="Repo path" hint="Absolute path on the host">
          <input
            required
            value={repoPath}
            onChange={(e) => setRepoPath(e.target.value)}
            className="w-full px-3 py-2 rounded-md border border-input bg-background text-sm font-mono"
            placeholder="/Users/you/src/payments"
          />
        </Field>
        <Field label="Branch">
          <input
            required
            value={branch}
            onChange={(e) => setBranch(e.target.value)}
            className="w-full px-3 py-2 rounded-md border border-input bg-background text-sm font-mono"
          />
        </Field>
      </div>

      <Field label="Delivery" hint="How the finished work should be handed off">
        <div className="space-y-3">
          <div className="flex gap-4 text-sm">
            <label className="inline-flex items-center gap-2">
              <input
                type="radio"
                name="delivery-mode"
                value="pr"
                checked={deliveryMode === "pr"}
                onChange={() => setDeliveryMode("pr")}
              />
              Open a pull request
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="radio"
                name="delivery-mode"
                value="local_folder"
                checked={deliveryMode === "local_folder"}
                onChange={() => setDeliveryMode("local_folder")}
              />
              Copy files to a local folder
            </label>
          </div>
          {deliveryMode === "local_folder" ? (
            <div className="space-y-2">
              <input
                value={deliveryDestination}
                onChange={(e) => setDeliveryDestination(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-input bg-background text-sm font-mono"
                placeholder="/Users/you/Desktop/agent-output"
              />
              <label className="inline-flex items-center gap-2 text-xs text-muted-foreground">
                <input
                  type="checkbox"
                  checked={deliveryOverwrite}
                  onChange={(e) => setDeliveryOverwrite(e.target.checked)}
                />
                Overwrite if destination is not empty
              </label>
              {deliveryError ? (
                <p className="text-xs text-destructive">{deliveryError}</p>
              ) : null}
            </div>
          ) : null}
        </div>
      </Field>

      <Field label="Metadata (JSON)" hint="Optional — e.g. ticket id, reporter">
        <textarea
          value={metadataText}
          onChange={(e) => setMetadataText(e.target.value)}
          rows={3}
          className="w-full px-3 py-2 rounded-md border border-input bg-background text-sm font-mono"
        />
        {metadataError ? (
          <p className="text-xs text-destructive mt-1">{metadataError}</p>
        ) : null}
      </Field>

      {mutation.error ? (
        <p className="text-sm text-destructive">
          Submit failed: {(mutation.error as Error).message}
        </p>
      ) : null}

      <button
        type="submit"
        disabled={mutation.isPending}
        className="inline-flex items-center px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium disabled:opacity-50"
      >
        {mutation.isPending ? "Submitting…" : "Submit task"}
      </button>
    </form>
  );
}

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block">
      <div className="flex items-baseline justify-between mb-1">
        <span className="text-sm font-medium">{label}</span>
        {hint ? <span className="text-xs text-muted-foreground">{hint}</span> : null}
      </div>
      {children}
    </label>
  );
}
