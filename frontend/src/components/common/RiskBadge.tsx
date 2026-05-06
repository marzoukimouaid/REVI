import { Badge } from "../ui/Badge";
import type { RiskLevel } from "../../types/analysis.types";

export function RiskBadge({ level }: { level: RiskLevel }) {
  const tone = {
    LOW: "green",
    MEDIUM: "yellow",
    HIGH: "red",
    CRITICAL: "red"
  }[level];

  return <Badge tone={tone}>{level}</Badge>;
}
