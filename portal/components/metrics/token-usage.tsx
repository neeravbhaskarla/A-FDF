export function TokenUsage({ usage }: { usage: Record<string, number> }) {
  const entries = Object.entries(usage ?? {});
  if (entries.length === 0) {
    return <p className="text-xs text-muted-foreground">No token usage yet.</p>;
  }
  return (
    <dl className="space-y-1">
      {entries.map(([k, v]) => (
        <div key={k} className="flex items-baseline justify-between text-xs">
          <dt className="text-muted-foreground font-mono">{k}</dt>
          <dd className="font-mono tabular-nums">{v.toLocaleString()}</dd>
        </div>
      ))}
    </dl>
  );
}
