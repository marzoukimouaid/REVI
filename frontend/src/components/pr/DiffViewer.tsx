import { memo, useMemo } from "react";
import type { DiffFile } from "../../types/diff.types";
import { AIComment } from "./AIComment";

export interface DiffViewerProps {
  files: DiffFile[];
}

const DiffViewerComponent = ({ files }: DiffViewerProps) => {
  const normalized = useMemo(() => files, [files]);

  return (
    <div className="space-y-4">
      {normalized.map((file) => (
        <div key={file.filename} className="rounded-card border border-border bg-surface">
          <div className="flex items-center justify-between border-b border-border px-4 py-2">
            <div>
              <p className="text-sm font-medium text-text">{file.filename}</p>
              <p className="text-xs text-text-dim">
                +{file.additions} / -{file.deletions}
              </p>
            </div>
            <span className="text-xs text-text-muted">{file.language ?? ""}</span>
          </div>
          <div className="divide-y divide-border">
            {file.hunks.map((hunk, hunkIndex) => (
              <div key={`${file.filename}-${hunkIndex}`} className="p-4 font-mono text-xs">
                <p className="text-text-dim">{hunk.header}</p>
                <div className="mt-2 space-y-1">
                  {hunk.lines.map((line, lineIndex) => (
                    <div
                      key={lineIndex}
                      className={`flex gap-4 rounded px-2 py-1 ${
                        line.type === "ADD"
                          ? "bg-[rgba(0,229,160,0.08)]"
                          : line.type === "DEL"
                            ? "bg-[rgba(240,82,82,0.08)]"
                            : ""
                      }`}
                    >
                      <span className="w-16 text-text-dim">{line.oldLineNum ?? ""}</span>
                      <span className="w-16 text-text-dim">{line.newLineNum ?? ""}</span>
                      <span className="text-text">{line.content}</span>
                    </div>
                  ))}
                </div>
                {hunk.comments.length > 0 && (
                  <div className="mt-3 space-y-2">
                    {hunk.comments.map((comment) => (
                      <AIComment key={comment.id} comment={comment} />
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
};

export const DiffViewer = memo(DiffViewerComponent);
