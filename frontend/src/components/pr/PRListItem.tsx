import type { PullRequest } from "../../types/pr.types";
import { Link } from "react-router-dom";
import { Badge } from "../ui/Badge";
import { RepoChip } from "../common/RepoChip";
import { RiskBadge } from "../common/RiskBadge";
import { Button } from "../ui/Button";
import { formatRelative } from "../../utils/date.utils";

export interface PRListItemProps {
  pr: PullRequest;
  onSelect?: (id: string) => void;
}

export function PRListItem({ pr, onSelect }: PRListItemProps) {
  return (
    <div className="flex items-center justify-between gap-4 rounded-card border border-border bg-surface px-4 py-3">
      <div className="flex-1">
        <div className="flex items-center gap-2">
          <Badge tone={pr.state === "MERGED" ? "purple" : "default"}>
            {pr.state}
          </Badge>
          <p className="text-sm font-medium text-text">
            #{pr.number} {pr.title}
          </p>
        </div>
        <div className="mt-2 flex items-center gap-2 text-xs text-text-dim">
          <RepoChip name={pr.repositoryId} />
          <span>{pr.author.login}</span>
          <span>{formatRelative(pr.updatedAt)}</span>
        </div>
      </div>
      <div className="flex items-center gap-2">
        {pr.analysis && <RiskBadge level={pr.analysis.riskLevel} />}
        <Link to={`/pull-requests/${pr.number}?repo=${encodeURIComponent(pr.repositoryId)}`}>
          <Button size="sm" variant="outline" onClick={() => onSelect?.(pr.id)}>
            View Diff
          </Button>
        </Link>
      </div>
    </div>
  );
}
