export function GenericPayloadView({ payload }: { payload: Record<string, unknown> }) {
  return (
    <pre className="text-xs font-mono bg-muted/60 px-3 py-2 rounded overflow-x-auto whitespace-pre-wrap">
      {JSON.stringify(payload, null, 2)}
    </pre>
  );
}
