import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";

export default function SecurityFindings() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-2xl">Security Findings</h1>
          <p className="text-sm text-text-muted">Critical issues across all repositories</p>
        </div>
        <Button variant="outline">Export CSV</Button>
      </div>

      <Card className="overflow-hidden">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-2 text-text-dim">
            <tr>
              <th className="px-4 py-3">Severity</th>
              <th className="px-4 py-3">Finding</th>
              <th className="px-4 py-3">File</th>
              <th className="px-4 py-3">PR</th>
              <th className="px-4 py-3">Repo</th>
              <th className="px-4 py-3">Agent</th>
              <th className="px-4 py-3">Time</th>
            </tr>
          </thead>
          <tbody>
            <tr className="border-t border-border">
              <td className="px-4 py-3 text-text-dim" colSpan={7}>
                No security findings available yet.
              </td>
            </tr>
          </tbody>
        </table>
      </Card>
    </div>
  );
}
