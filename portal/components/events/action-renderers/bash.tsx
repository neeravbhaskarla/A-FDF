export function BashActionView({ payload }: { payload: Record<string, unknown> }) {
  const cmd = typeof payload.command === "string" ? payload.command : JSON.stringify(payload);
  return (
    <pre className="text-xs font-mono bg-muted/60 px-3 py-2 rounded overflow-x-auto">
      $ {cmd}
    </pre>
  );
}
