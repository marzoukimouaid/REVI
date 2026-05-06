import client from "./client";
import type { PullRequest, PullRequestState } from "../types/pr.types";

export interface PullRequestsResponse {
  count: number;
  pull_requests: Array<{
    id: number;
    number: number;
    title: string;
    description?: string;
    state: string;
    created_at: string;
    updated_at: string;
    author: string;
    repository: string;
    url: string;
    unified_diff: string;
  }>;
}

export interface PullRequestDetailResponse {
  id: number;
  number: number;
  title: string;
  description?: string;
  state: string;
  created_at: string;
  updated_at: string;
  author: string;
  repository: string;
  url: string;
  unified_diff: string;
  additions: number;
  deletions: number;
  changed_files: number;
  analysis?: any;
}

const normalizeState = (state: string): PullRequestState => {
  if (state.toLowerCase() === "open") {
    return "OPEN";
  }
  if (state.toLowerCase() === "closed") {
    return "CLOSED";
  }
  return "MERGED";
};

const mapPullRequest = (raw: PullRequestsResponse["pull_requests"][number]): PullRequest => ({
  id: String(raw.id),
  number: raw.number,
  title: raw.title,
  body: raw.description,
  state: normalizeState(raw.state),
  author: { login: raw.author, avatarUrl: "" },
  baseRef: "",
  headRef: "",
  repositoryId: raw.repository,
  createdAt: raw.created_at,
  updatedAt: raw.updated_at
});

export const pullRequestsApi = {
  async list() {
    const response = await client.get<PullRequestsResponse>("/pull_requests");
    return {
      count: response.data.count,
      items: response.data.pull_requests.map(mapPullRequest)
    };
  },
  async getByNumber(prNumber: number, repo: string) {
    const response = await client.get<PullRequestDetailResponse>(`/pull_requests/${prNumber}`,
      {
        params: { repo }
      }
    );
    const raw = response.data;
    const pr: PullRequest = {
      id: String(raw.id),
      number: raw.number,
      title: raw.title,
      body: raw.description,
      state: normalizeState(raw.state),
      author: { login: raw.author, avatarUrl: "" },
      baseRef: "",
      headRef: "",
      repositoryId: raw.repository,
      createdAt: raw.created_at,
      updatedAt: raw.updated_at
    };
    // attach analysis into the PR object so components can access `pr.analysis`
    if ((raw as any).analysis) {
      (pr as any).analysis = (raw as any).analysis;
    }
    return {
      pr,
      unifiedDiff: raw.unified_diff,
      analysis: (raw as any).analysis ?? null,
      stats: {
        additions: raw.additions,
        deletions: raw.deletions,
        changedFiles: raw.changed_files
      }
    };
  }
};
