import { useMemo } from "react";
import { StatCard } from "../components/common/StatCard";
import { Card } from "../components/ui/Card";
import { PRListItem } from "../components/pr/PRListItem";
import { AgentStatusPanel } from "../components/agents/AgentStatusPanel";
import { Skeleton } from "../components/ui/Skeleton";
import { usePullRequests } from "../hooks/usePullRequests";

export default function Dashboard() {
  const { data, isLoading, isError } = usePullRequests();
  const stats = useMemo(
    () => [
      { label: "Total PRs analyzed", value: "1,284", delta: "+12% this week", accent: "accent" },
      { label: "Security findings", value: "38", delta: "8 critical", accent: "red" },
      { label: "Avg review time", value: "92s", delta: "-8% vs last week", accent: "blue" },
      { label: "Pending reviews", value: "6", delta: "3 in progress", accent: "yellow" }
    ],
    []
  );

  return (
    <div className="space-y-6 fade-up">
      <section>
        <h1 className="font-display text-3xl">Pull Request Intelligence</h1>
        <p className="mt-2 text-sm text-text-muted">4 repositories active · Last scan 2m ago</p>
      </section>

      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {stats.map((stat) => (
          <StatCard key={stat.label} {...stat} />
        ))}
      </section>

      <section className="grid gap-6 lg:grid-cols-[3fr_1fr]">
        <Card className="p-4">
          <div className="flex items-center justify-between">
            <p className="text-sm font-medium text-text">Latest Pull Requests</p>
            <span className="text-xs text-text-dim">{data?.count ?? 0} total</span>
          </div>
          <div className="mt-4 space-y-3">
            {isLoading && (
              <div className="space-y-2">
                <Skeleton className="h-16" />
                <Skeleton className="h-16" />
              </div>
            )}
            {isError && (
              <p className="text-sm text-red">Unable to load pull requests.</p>
            )}
            {data?.items.map((pr) => (
              <PRListItem key={pr.id} pr={pr} />
            ))}
          </div>
        </Card>

        <div className="space-y-4">
          <Card className="p-4">
            <p className="text-sm font-medium text-text">Agent Status</p>
            <div className="mt-3">
              {isLoading ? (
                <Skeleton className="h-24" />
              ) : (
                <>
                  <AgentStatusPanel agents={[]} />
                  <p className="mt-3 text-xs text-text-dim">No agent telemetry yet.</p>
                </>
              )}
            </div>
          </Card>
          <Card className="p-4">
            <p className="text-sm font-medium text-text">Activity Feed</p>
            <div className="mt-3 space-y-2 text-xs text-text-dim">
              <p>[08:20] Security Agent started PR #341</p>
              <p>[08:18] PR #339 queued for analysis</p>
            </div>
          </Card>
        </div>
      </section>
    </div>
  );
}
