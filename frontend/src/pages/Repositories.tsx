import { useMemo } from "react";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { usePullRequests } from "../hooks/usePullRequests";
import { Skeleton } from "../components/ui/Skeleton";

export default function Repositories() {
  const { data, isLoading } = usePullRequests();
  const repos = useMemo(() => {
    const counts: Record<string, number> = {};
    (data?.items ?? []).forEach((pr) => {
      counts[pr.repositoryId] = (counts[pr.repositoryId] ?? 0) + 1;
    });
    return Object.entries(counts).map(([name, prs]) => ({ name, prs }));
  }, [data]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-2xl">Repositories</h1>
          <p className="text-sm text-text-muted">Connected GitHub installations</p>
        </div>
        <Button>Install GitHub App</Button>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {isLoading && (
          <>
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
          </>
        )}
        {repos.map((repo) => (
          <Card key={repo.name} className="p-4">
            <p className="font-medium text-text">{repo.name}</p>
            <p className="mt-1 text-sm text-text-muted">Connected repository</p>
            <div className="mt-4 flex items-center justify-between text-xs text-text-dim">
              <span>{repo.prs} PRs</span>
              <span>Avg risk --</span>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
