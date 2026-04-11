export function BashObservationView({ payload }: { payload: Record<string, unknown> }) {
  const stdout = typeof payload.stdout === "string" ? payload.stdout : "";
  const stderr = typeof payload.stderr === "string" ? payload.stderr : "";
  const code = typeof payload.exit_code === "number" ? payload.exit_code : undefined;
  return (
    <div className="space-y-1">
      <p className="text-xs text-muted-foreground">
        exit {code ?? "?"}
      </p>
      {stdout ? (
        <pre className="text-xs font-mono bg-muted/60 px-3 py-2 rounded overflow-x-auto max-h-64 whitespace-pre-wrap">
          {stdout}
        </pre>
      ) : null}
      {stderr ? (
        <pre className="text-xs font-mono bg-red-50 text-red-900 px-3 py-2 rounded overflow-x-auto max-h-64 whitespace-pre-wrap">
          {stderr}
        </pre>
      ) : null}
    </div>
  );
}
