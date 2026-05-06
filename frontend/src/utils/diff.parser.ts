import type { DiffFile, DiffHunk, DiffLine } from "../types/diff.types";

export function parseUnifiedDiff(diffText: string): DiffFile[] {
  const files: DiffFile[] = [];
  const lines = diffText.split("\n");
  let currentFile: DiffFile | null = null;
  let currentHunk: DiffHunk | null = null;
  let oldLine = 0;
  let newLine = 0;

  const pushFile = () => {
    if (currentFile) {
      files.push(currentFile);
    }
  };

  for (const line of lines) {
    if (line.startsWith("diff --git")) {
      pushFile();
      currentFile = {
        filename: "",
        additions: 0,
        deletions: 0,
        hunks: []
      };
      currentHunk = null;
      continue;
    }

    if (line.startsWith("+++ b/")) {
      if (currentFile) {
        currentFile.filename = line.replace("+++ b/", "");
      }
      continue;
    }

    if (line.startsWith("@@")) {
      const header = line;
      const match = /@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(line);
      oldLine = match ? Number(match[1]) : 0;
      newLine = match ? Number(match[2]) : 0;
      currentHunk = {
        header,
        lines: [],
        comments: []
      };
      currentFile?.hunks.push(currentHunk);
      continue;
    }

    if (!currentHunk) {
      continue;
    }

    const diffLine: DiffLine = {
      type: "CONTEXT",
      content: line
    };

    if (line.startsWith("+")) {
      diffLine.type = "ADD";
      diffLine.newLineNum = newLine++;
      currentFile!.additions += 1;
      diffLine.content = line.slice(1);
    } else if (line.startsWith("-")) {
      diffLine.type = "DEL";
      diffLine.oldLineNum = oldLine++;
      currentFile!.deletions += 1;
      diffLine.content = line.slice(1);
    } else {
      diffLine.type = "CONTEXT";
      diffLine.oldLineNum = oldLine++;
      diffLine.newLineNum = newLine++;
      diffLine.content = line.startsWith(" ") ? line.slice(1) : line;
    }

    currentHunk.lines.push(diffLine);
  }

  pushFile();
  return files.filter((file) => file.filename);
}
