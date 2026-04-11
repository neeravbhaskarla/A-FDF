import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Sidebar } from "@/components/layout/sidebar";
import { QueryProvider } from "@/lib/query-client";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "Agentic SDLC Portal",
  description: "Developer console for the enterprise agentic SDLC framework",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <QueryProvider>
          <div className="flex min-h-screen">
            <Sidebar />
            <main className="flex-1 flex flex-col min-w-0">{children}</main>
          </div>
        </QueryProvider>
      </body>
    </html>
  );
}
