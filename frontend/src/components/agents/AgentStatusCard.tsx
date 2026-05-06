import type { AgentStatus } from "../../types/agent.types";
import { Card } from "../ui/Card";
import { Badge } from "../ui/Badge";

export interface AgentStatusCardProps {
  status: AgentStatus;
}

export function AgentStatusCard({ status }: AgentStatusCardProps) {
  const tone =
    status.status === "RUNNING"
      ? "yellow"
      : status.status === "ERROR"
        ? "red"
        : status.status === "COMPLETE"
          ? "green"
          : "default";

  return (
    <Card className="p-4">
      <div className="flex items-center justify-between">
        <p className="font-medium text-text">{status.name}</p>
        <Badge tone={tone}>{status.status}</Badge>
      </div>
      <div className="mt-3 text-xs text-text-dim">
        <p>Current PR: {status.currentPrId ?? "Idle"}</p>
        <p>Last run: {status.lastRunAt}</p>
      </div>
      <div className="mt-3 flex items-center justify-between text-xs text-text-muted">
        <span>PRs: {status.todayStats.prsAnalyzed}</span>
        <span>Issues: {status.todayStats.issuesFound}</span>
        <span>Avg: {Math.round(status.todayStats.avgDurationMs / 1000)}s</span>
      </div>
    </Card>
  );
}
