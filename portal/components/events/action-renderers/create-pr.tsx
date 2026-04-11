export function CreatePRActionView({ payload }: { payload: Record<string, unknown> }) {
  const title = typeof payload.title === "string" ? payload.title : "(untitled)";
  const branch = typeof payload.branch === "string" ? payload.branch : undefined;
  return (
    <div className="border border-emerald-300 bg-emerald-50 rounded px-3 py-2">
      <p className="text-xs font-semibold text-emerald-800">Create PR</p>
      <p className="text-xs text-emerald-900 mt-0.5">{title}</p>
      {branch ? (
        <p className="text-xs font-mono text-emerald-700 mt-0.5">branch: {branch}</p>
      ) : null}
    </div>
  );
}
