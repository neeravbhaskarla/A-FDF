export function WriteFileActionView({ payload }: { payload: Record<string, unknown> }) {
  const path = typeof payload.path === "string" ? payload.path : "(unknown)";
  const content = typeof payload.content === "string" ? payload.content : "";
  const preview = content.split("\n").slice(0, 20).join("\n");
  const truncated = content.split("\n").length > 20;
  return (
    <div className="space-y-1">
      <p className="text-xs font-mono text-muted-foreground">write → {path}</p>
      <pre className="text-xs font-mono bg-muted/60 px-3 py-2 rounded overflow-x-auto whitespace-pre">
        {preview}
        {truncated ? "\n…" : ""}
      </pre>
    </div>
  );
}
