import client from "./client";

export interface RepositorySummary {
  id: string;
  name: string;
  fullName: string;
  description?: string;
  prCount: number;
  riskAverage: number;
}

export const repositoriesApi = {
  async list() {
    const response = await client.get<RepositorySummary[]>("/repositories");
    return response.data;
  }
};
