"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { AlertTriangle, Bot, GitPullRequest, Inbox, Workflow } from "lucide-react";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/tasks", label: "Tasks", icon: Inbox },
  { href: "/escalations", label: "Escalations", icon: AlertTriangle },
  { href: "/blueprints", label: "Blueprints", icon: Workflow },
  { href: "/agents", label: "Agents", icon: Bot },
] as const;

export function Sidebar() {
  const pathname = usePathname();
  return (
    <aside className="w-56 border-r border-border bg-muted/30 flex flex-col">
      <div className="px-5 h-14 flex items-center border-b border-border">
        <GitPullRequest className="h-5 w-5 mr-2 text-primary" />
        <span className="font-semibold text-sm">Agentic SDLC</span>
      </div>
      <nav className="flex-1 py-3 px-2 space-y-1">
        {NAV.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(`${href}/`);
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-2 px-3 py-2 rounded-md text-sm transition-colors",
                active
                  ? "bg-accent text-accent-foreground font-medium"
                  : "text-muted-foreground hover:bg-accent/60 hover:text-foreground",
              )}
            >
              <Icon className="h-4 w-4" />
              {label}
            </Link>
          );
        })}
      </nav>
      <div className="p-3 text-xs text-muted-foreground border-t border-border">
        v0.1.0 · portal
      </div>
    </aside>
  );
}
