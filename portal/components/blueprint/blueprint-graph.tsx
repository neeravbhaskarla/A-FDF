"use client";

import { useBlueprint } from "@/lib/hooks/use-blueprints";
import { cn } from "@/lib/utils";

// Simple vertical DAG rendering — one node per row, connected by a left rail.
// reactflow is pulled in for future use but overkill for the current linear
// blueprint shape. Swap in when we add branching.
export function BlueprintGraph({
  blueprint,
  currentNode,
}: {
  blueprint: string | undefined;
  currentNode: string | null | undefined;
}) {
  const { data, isLoading } = useBlueprint(blueprint);

  return (
    <div className="flex flex-col h-full bg-card">
      <div className="h-10 px-4 flex items-center border-b border-border shrink-0">
        <h2 className="text-xs font-semibold uppercase text-muted-foreground tracking-wide">
          Blueprint {blueprint ? `· ${blueprint}` : ""}
        </h2>
      </div>
      <div className="flex-1 overflow-y-auto p-4">
        {isLoading ? (
          <p className="text-sm text-muted-foreground">Loading graph…</p>
        ) : !data ? null : (
          <ol className="relative border-l-2 border-border ml-3 space-y-3">
            {data.nodes.map((node) => {
              const isGate = isGateNode(node);
              const isActive = node === currentNode;
              return (
                <li key={node} className="relative pl-5">
                  <span
                    className={cn(
                      "absolute -left-[9px] top-1 h-4 w-4 rounded-full border-2",
                      isActive
                        ? "bg-primary border-primary ring-4 ring-primary/20"
                        : isGate
                          ? "bg-muted border-slate-400"
                          : "bg-background border-blue-400",
                    )}
                  />
                  <div
                    className={cn(
                      "text-xs font-mono",
                      isActive ? "text-foreground font-semibold" : "text-muted-foreground",
                    )}
                  >
                    {node}
                  </div>
                  <div className="text-[10px] text-muted-foreground">
                    {isGate ? "gate" : "llm"}
                  </div>
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </div>
  );
}

function isGateNode(name: string): boolean {
  return (
    name.startsWith("verify_") ||
    name.startsWith("run_") ||
    name.endsWith("_gate") ||
    name === "escalate_or_pr"
  );
}
