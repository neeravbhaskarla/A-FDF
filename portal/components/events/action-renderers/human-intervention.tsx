export function HumanInterventionActionView({
  payload,
}: {
  payload: Record<string, unknown>;
}) {
  const reason = typeof payload.reason === "string" ? payload.reason : "(no reason given)";
  return (
    <div className="border border-amber-300 bg-amber-50 rounded px-3 py-2">
      <p className="text-xs font-semibold text-amber-800 mb-1">Escalation requested</p>
      <p className="text-xs text-amber-900">{reason}</p>
    </div>
  );
}
