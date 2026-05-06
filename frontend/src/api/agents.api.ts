import client from "./client";
import type { AgentStatus } from "../types/agent.types";

export const agentsApi = {
  async status() {
    const response = await client.get<AgentStatus[]>("/agents/status");
    return response.data;
  }
};
