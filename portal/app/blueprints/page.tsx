"use client";

import { useBlueprints } from "@/lib/hooks/use-blueprints";

export default function BlueprintsPage() {
  const { data, isLoading } = useBlueprints();

  return (
    <div className="flex flex-col flex-1 min-w-0">
      <header className="h-14 border-b border-border flex items-center px-6">
        <h1 className="text-lg font-semibold">Blueprints</h1>
      </header>
      <div className="flex-1 p-6 overflow-auto space-y-4 max-w-3xl">
        {isLoading ? (
          <p className="text-sm text-muted-foreground">Loading…</p>
        ) : (
          (data?.blueprints ?? []).map((b) => (
            <div key={b.name} className="border border-border rounded-lg p-4 bg-card">
              <h2 className="font-mono text-sm font-semibold">{b.name}</h2>
              <p className="text-xs text-muted-foreground mt-1">{b.description}</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {b.nodes.map((n) => (
                  <span
                    key={n}
                    className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-mono bg-muted border border-border"
                  >
                    {n}
                  </span>
                ))}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
