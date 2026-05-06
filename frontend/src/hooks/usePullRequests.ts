import { useQuery } from "@tanstack/react-query";
import { pullRequestsApi } from "../api/pullRequests.api";

export function usePullRequests() {
  return useQuery({
    queryKey: ["pull-requests"],
    queryFn: () => pullRequestsApi.list(),
    refetchInterval: 30_000
  });
}
