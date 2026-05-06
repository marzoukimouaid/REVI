import { Card } from "../components/ui/Card";
import { AgentStatusPanel } from "../components/agents/AgentStatusPanel";
import { useAgentStatus } from "../hooks/useAgentStatus";
import { Skeleton } from "../components/ui/Skeleton";

export default function AgentsMonitor() {
  const { data, isLoading, isError } = useAgentStatus();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl">Agents Monitor</h1>
        <p className="text-sm text-text-muted">Live agent status and event stream</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        {isLoading && <Skeleton className="h-36" />}
        {isError && <p className="text-sm text-red">Unable to load agent status.</p>}
        {data && <AgentStatusPanel agents={data} />}
      </div>
      <Card className="p-4">
        <p className="text-sm font-medium text-text">Live Event Log</p>
        <div className="mt-3 space-y-2 text-xs text-text-dim">
          <p>No events yet.</p>
        </div>
      </Card>
    </div>
  );
}
