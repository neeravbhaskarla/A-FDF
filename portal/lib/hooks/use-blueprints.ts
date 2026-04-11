"use client";

import { useQuery } from "@tanstack/react-query";
import { getBlueprint, listBlueprints } from "@/lib/api/blueprints";

export function useBlueprints() {
  return useQuery({
    queryKey: ["blueprints"],
    queryFn: listBlueprints,
    staleTime: 5 * 60 * 1000,
  });
}

export function useBlueprint(name: string | undefined) {
  return useQuery({
    queryKey: ["blueprint", name],
    queryFn: () => getBlueprint(name as string),
    enabled: Boolean(name),
    staleTime: 5 * 60 * 1000,
  });
}
