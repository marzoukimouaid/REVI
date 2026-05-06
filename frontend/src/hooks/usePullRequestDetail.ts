import { useQuery } from "@tanstack/react-query";
import { pullRequestsApi } from "../api/pullRequests.api";

export function usePullRequestDetail(prNumber?: number, repo?: string) {
  return useQuery({
    queryKey: ["pull-request", prNumber, repo],
    queryFn: () => pullRequestsApi.getByNumber(prNumber ?? 0, repo ?? ""),
    enabled: Boolean(prNumber && repo)
  });
}
