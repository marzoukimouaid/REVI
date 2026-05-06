import type { PRAnalysis } from "./analysis.types";

export type PullRequestState = "OPEN" | "MERGED" | "CLOSED" | "ANALYZING";

export interface PullRequestAuthor {
  login: string;
  avatarUrl: string;
}

export interface PullRequest {
  id: string;
  number: number;
  title: string;
  body?: string;
  state: PullRequestState;
  author: PullRequestAuthor;
  baseRef: string;
  headRef: string;
  repositoryId: string;
  createdAt: string;
  updatedAt: string;
  analysis?: PRAnalysis;
}
