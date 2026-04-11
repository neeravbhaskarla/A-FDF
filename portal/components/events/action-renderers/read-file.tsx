export function ReadFileActionView({ payload }: { payload: Record<string, unknown> }) {
  const path = typeof payload.path === "string" ? payload.path : "(unknown)";
  return (
    <p className="text-xs font-mono text-muted-foreground">read → {path}</p>
  );
}
