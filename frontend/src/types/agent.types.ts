export interface AgentStatus {
  name: string;
  status: "IDLE" | "RUNNING" | "COMPLETE" | "ERROR";
  currentPrId?: string;
  lastRunAt: string;
  todayStats: {
    prsAnalyzed: number;
    issuesFound: number;
    avgDurationMs: number;
  };
}
