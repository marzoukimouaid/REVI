import type { RiskLevel } from "../types/analysis.types";

export function scoreToRiskLevel(score: number): RiskLevel {
  if (score >= 85) {
    return "CRITICAL";
  }
  if (score >= 65) {
    return "HIGH";
  }
  if (score >= 40) {
    return "MEDIUM";
  }
  return "LOW";
}
