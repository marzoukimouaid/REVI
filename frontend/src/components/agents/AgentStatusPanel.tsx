import type { AgentStatus } from "../../types/agent.types";
import { AgentStatusCard } from "./AgentStatusCard";

export interface AgentStatusPanelProps {
  agents: AgentStatus[];
}

export function AgentStatusPanel({ agents }: AgentStatusPanelProps) {
  return (
    <div className="space-y-3">
      {agents.map((agent) => (
        <AgentStatusCard key={agent.name} status={agent} />
      ))}
    </div>
  );
}
