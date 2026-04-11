export function ErrorObservationView({ payload }: { payload: Record<string, unknown> }) {
  const message = typeof payload.message === "string" ? payload.message : JSON.stringify(payload);
  return (
    <pre className="text-xs font-mono bg-red-50 text-red-900 px-3 py-2 rounded overflow-x-auto whitespace-pre-wrap">
      {message}
    </pre>
  );
}
