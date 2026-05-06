import { create } from "zustand";
import type { AgentStatus } from "../types/agent.types";

export interface AgentEvent {
  id: string;
  timestamp: string;
  agentName: string;
  eventType: string;
  message: string;
}

interface AgentsState {
  statuses: Record<string, AgentStatus>;
  events: AgentEvent[];
  updateStatus: (status: AgentStatus) => void;
  addEvent: (event: AgentEvent) => void;
  reset: () => void;
}

export const useAgentsStore = create<AgentsState>((set) => ({
  statuses: {},
  events: [],
  updateStatus: (status) =>
    set((state) => ({
      statuses: {
        ...state.statuses,
        [status.name]: status
      }
    })),
  addEvent: (event) =>
    set((state) => ({
      events: [event, ...state.events].slice(0, 50)
    })),
  reset: () => set({ statuses: {}, events: [] })
}));
