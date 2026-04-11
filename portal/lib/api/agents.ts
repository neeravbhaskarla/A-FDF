import { apiFetch } from "./client";
import type { AgentInfo, AgentsResponse } from "./types";

export function listAgents(): Promise<AgentsResponse> {
  return apiFetch<AgentsResponse>("/agents");
}

export function getAgent(name: string): Promise<AgentInfo> {
  return apiFetch<AgentInfo>(`/agents/${name}`);
}
