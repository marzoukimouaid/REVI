import { Card } from "../components/ui/Card";
import { ReviewVolumeChart } from "../components/analytics/ReviewVolumeChart";
import { RiskTrendChart } from "../components/analytics/RiskTrendChart";
import { FindingsByCategoryChart } from "../components/analytics/FindingsByCategoryChart";

export default function Analytics() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl">Analytics</h1>
        <p className="text-sm text-text-muted">Historical trend analysis and quality metrics</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-4">
          <p className="text-sm font-medium text-text">Review volume</p>
          <p className="text-xs text-text-dim">No analytics data available yet.</p>
        </Card>
        <Card className="p-4">
          <p className="text-sm font-medium text-text">Average risk score</p>
          <p className="text-xs text-text-dim">No analytics data available yet.</p>
        </Card>
        <Card className="p-4 lg:col-span-2">
          <p className="text-sm font-medium text-text">Findings by category</p>
          <p className="text-xs text-text-dim">No analytics data available yet.</p>
        </Card>
      </div>
    </div>
  );
}
