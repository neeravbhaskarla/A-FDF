import { apiFetch } from "./client";
import type { BlueprintInfo, BlueprintsResponse } from "./types";

export function listBlueprints(): Promise<BlueprintsResponse> {
  return apiFetch<BlueprintsResponse>("/blueprints");
}

export function getBlueprint(name: string): Promise<BlueprintInfo> {
  return apiFetch<BlueprintInfo>(`/blueprints/${name}`);
}
