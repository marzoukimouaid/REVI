import type { AIComment as AICommentType } from "../../types/comment.types";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";

export interface AICommentProps {
  comment: AICommentType;
}

export function AIComment({ comment }: AICommentProps) {
  const tone =
    comment.severity === "CRITICAL" || comment.severity === "HIGH"
      ? "red"
      : comment.severity === "MEDIUM"
        ? "yellow"
        : "blue";

  return (
    <div className="rounded-card border border-border bg-surface-2 p-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Badge tone={tone}>{comment.severity}</Badge>
          <p className="text-xs text-text-dim">{comment.agentName}</p>
        </div>
        <Button size="sm" variant="ghost">
          Copy suggestion
        </Button>
      </div>
      <p className="mt-2 text-sm text-text">{comment.message}</p>
      {comment.suggestion && (
        <pre className="mt-2 rounded-card bg-bg p-2 text-xs text-text-muted">
          {comment.suggestion}
        </pre>
      )}
    </div>
  );
}
