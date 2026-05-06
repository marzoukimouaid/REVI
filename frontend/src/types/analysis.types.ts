export type Verdict = "APPROVE" | "REQUEST_CHANGES" | "NEEDS_DISCUSSION";
export type RiskLevel = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface Finding {
  id: string;
  agentName: string;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "INFO";
  type: "SECURITY" | "QUALITY" | "PERFORMANCE" | "ARCHITECTURE";
  title: string;
  description: string;
  suggestion?: string;
  file: string;
  line: number;
  prId: string;
}

export interface TimelineEvent {
  id: string;
  label: string;
  timestamp: string;
  status: "PENDING" | "DONE" | "ERROR";
}

export interface PRAnalysis {
  id: string;
  prId: string;
  verdict: Verdict;
  scores: {
    security: number;
    quality: number;
    performance: number;
    architecture: number;
  };
  riskLevel: RiskLevel;
  summary: string;
  findings: Finding[];
  timeline: TimelineEvent[];
  completedAt: string;
}
