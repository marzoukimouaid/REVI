import type { PullRequest } from "../../types/pr.types";
import { Card } from "../ui/Card";
import { RepoChip } from "../common/RepoChip";

export interface PRDetailProps {
  pr: PullRequest;
}

export function PRDetail({ pr }: PRDetailProps) {
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm text-text-muted">PR #{pr.number}</p>
          <h2 className="mt-1 font-display text-xl">{pr.title}</h2>
          <div className="mt-2 flex items-center gap-2 text-xs text-text-dim">
            <RepoChip name={pr.repositoryId} />
            <span>{pr.baseRef}</span>
            <span>→</span>
            <span>{pr.headRef}</span>
          </div>
        </div>
        <div className="text-right text-xs text-text-dim">
          <p>{pr.author.login}</p>
          <p>{pr.updatedAt}</p>
        </div>
      </div>
      {pr.analysis?.summary && (
        <p className="mt-4 text-sm text-text-muted">{pr.analysis.summary}</p>
      )}
    </Card>
  );
}
