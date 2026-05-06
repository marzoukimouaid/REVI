import { Card } from "../ui/Card";
import type { Verdict } from "../../types/analysis.types";

export interface VerdictCardProps {
  verdict: Verdict;
}

export function VerdictCard({ verdict }: VerdictCardProps) {
  const tone =
    verdict === "APPROVE" ? "text-accent" : verdict === "REQUEST_CHANGES" ? "text-red" : "text-yellow";

  return (
    <Card className="p-4">
      <p className="text-xs uppercase text-text-dim">Verdict</p>
      <p className={`mt-2 font-display text-xl ${tone}`}>{verdict}</p>
      <p className="mt-2 text-xs text-text-muted">Based on agent consensus</p>
    </Card>
  );
}
