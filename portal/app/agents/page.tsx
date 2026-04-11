"use client";

import { useQuery } from "@tanstack/react-query";
import { listAgents } from "@/lib/api/agents";

export default function AgentsPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["agents"],
    queryFn: listAgents,
    staleTime: 5 * 60 * 1000,
  });

  return (
    <div className="flex flex-col flex-1 min-w-0">
      <header className="h-14 border-b border-border flex items-center px-6">
        <h1 className="text-lg font-semibold">Agents</h1>
      </header>
      <div className="flex-1 p-6 overflow-auto max-w-3xl">
        {isLoading ? (
          <p className="text-sm text-muted-foreground">Loading…</p>
        ) : (
          <div className="border border-border rounded-lg overflow-hidden bg-card">
            <table className="w-full text-sm">
              <thead className="bg-muted/50 text-muted-foreground text-xs uppercase">
                <tr>
                  <th className="text-left px-4 py-2 font-medium">Name</th>
                  <th className="text-left px-4 py-2 font-medium">Model</th>
                  <th className="text-left px-4 py-2 font-medium">Description</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {(data?.agents ?? []).map((a) => (
                  <tr key={a.name}>
                    <td className="px-4 py-2 font-mono text-xs">{a.name}</td>
                    <td className="px-4 py-2 font-mono text-xs text-muted-foreground">
                      {a.model}
                    </td>
                    <td className="px-4 py-2 text-xs">{a.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
