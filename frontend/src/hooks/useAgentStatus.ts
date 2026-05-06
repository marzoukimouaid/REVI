import { useQuery } from "@tanstack/react-query";
import { agentsApi } from "../api/agents.api";

export function useAgentStatus() {
  return useQuery({
    queryKey: ["agents"],
    queryFn: agentsApi.status,
    refetchInterval: 30_000
  });
}
