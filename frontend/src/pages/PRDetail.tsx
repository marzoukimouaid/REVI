import { useMemo } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { PRDetail as PRHeader } from "../components/pr/PRDetail";
import { DiffViewer } from "../components/pr/DiffViewer";
import { VerdictCard } from "../components/pr/VerdictCard";
import { RiskScoreBar } from "../components/pr/RiskScoreBar";
import { Timeline } from "../components/common/Timeline";
import { Card } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Skeleton";
import { usePullRequestDetail } from "../hooks/usePullRequestDetail";
import { parseUnifiedDiff } from "../utils/diff.parser";

export default function PRDetail() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const repo = params.get("repo") ?? undefined;
  const prNumber = id ? Number(id) : undefined;
  const { data, isLoading, isError } = usePullRequestDetail(prNumber, repo);

  const files = useMemo(() => {
    if (!data?.unifiedDiff) {
      return [];
    }
    return parseUnifiedDiff(data.unifiedDiff);
  }, [data]);

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_280px]">
      <div className="space-y-6">
        {!repo && (
          <p className="text-sm text-yellow">Missing repository context for this PR.</p>
        )}
        {isLoading && <Skeleton className="h-32" />}
        {isError && <p className="text-sm text-red">Unable to load pull request.</p>}
        {data?.pr && <PRHeader pr={data.pr} />}
        {data?.pr && <DiffViewer files={files} />}
      </div>
      <div className="space-y-4">
        <VerdictCard verdict={data?.pr.analysis?.verdict ?? "NEEDS_DISCUSSION"} />
        <Card className="p-4 space-y-3">
          <p className="text-xs uppercase text-text-dim">Risk Breakdown</p>
          <RiskScoreBar label="Security" score={data?.pr.analysis?.scores.security ?? 0} />
          <RiskScoreBar label="Quality" score={data?.pr.analysis?.scores.quality ?? 0} />
          <RiskScoreBar label="Performance" score={data?.pr.analysis?.scores.performance ?? 0} />
          <RiskScoreBar label="Architecture" score={data?.pr.analysis?.scores.architecture ?? 0} />
        </Card>
        <Card className="p-4">
          <p className="text-xs uppercase text-text-dim">Timeline</p>
          <div className="mt-3">
            <Timeline events={data?.pr.analysis?.timeline ?? []} />
          </div>
        </Card>
      </div>
    </div>
  );
}
