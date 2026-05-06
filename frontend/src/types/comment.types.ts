export interface AIComment {
  id: string;
  agentName: string;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "INFO";
  lineRef: number;
  message: string;
  suggestion?: string;
}
