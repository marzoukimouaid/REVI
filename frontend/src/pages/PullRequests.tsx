import { useMemo, useState } from "react";
import { Input } from "../components/ui/Input";
import { Button } from "../components/ui/Button";
import { PRListItem } from "../components/pr/PRListItem";
import { Skeleton } from "../components/ui/Skeleton";
import { usePullRequests } from "../hooks/usePullRequests";

export default function PullRequests() {
  const { data, isLoading, isError } = usePullRequests();
  const [query, setQuery] = useState("");
  const filtered = useMemo(
    () =>
      (data?.items ?? []).filter((pr) =>
        pr.title.toLowerCase().includes(query.toLowerCase())
      ),
    [data, query]
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl">Pull Requests</h1>
          <p className="text-sm text-text-muted">All open and merged review sessions</p>
        </div>
        <Input
          placeholder="Search by title or PR number"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="w-64"
        />
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {[
          "All",
          "Open",
          "Merged",
          "High Risk",
          "Security",
          "Pending"
        ].map((filter) => (
          <Button key={filter} size="sm" variant="outline">
            {filter}
          </Button>
        ))}
      </div>

      <div className="space-y-3">
        {isLoading && (
          <div className="space-y-2">
            <Skeleton className="h-16" />
            <Skeleton className="h-16" />
            <Skeleton className="h-16" />
          </div>
        )}
        {isError && <p className="text-sm text-red">Unable to load pull requests.</p>}
        {filtered.map((pr) => (
          <PRListItem key={pr.id} pr={pr} />
        ))}
      </div>
    </div>
  );
}
