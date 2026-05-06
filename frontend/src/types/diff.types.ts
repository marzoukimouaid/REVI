import type { AIComment } from "./comment.types";

export interface DiffLine {
  type: "ADD" | "DEL" | "CONTEXT";
  oldLineNum?: number;
  newLineNum?: number;
  content: string;
}

export interface DiffHunk {
  header: string;
  lines: DiffLine[];
  comments: AIComment[];
}

export interface DiffFile {
  filename: string;
  language?: string;
  additions: number;
  deletions: number;
  hunks: DiffHunk[];
}
