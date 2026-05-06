import { useEffect, useRef } from "react";
import { useAgentsStore } from "../store/agents.store";
import { useNotificationsStore } from "../store/notifications.store";
import { useAuthStore } from "../store/auth.store";

interface ServerEvent {
  type: string;
  payload: Record<string, unknown> & { prId?: string; agentName?: string };
}

export function useWebSocket() {
  const socketRef = useRef<WebSocket | null>(null);
  const token = useAuthStore((state) => state.accessToken);
  const addEvent = useAgentsStore((state) => state.addEvent);
  const updateStatus = useAgentsStore((state) => state.updateStatus);
  const addNotification = useNotificationsStore((state) => state.add);

  useEffect(() => {
    const wsUrl = import.meta.env.VITE_WS_URL as string | undefined;

    if (!token || !wsUrl) {
      return;
    }

    const socket = new WebSocket(`${wsUrl}?token=${token}`);
    socketRef.current = socket;

    socket.onmessage = (event) => {
      const data = JSON.parse(event.data) as ServerEvent;
      const now = new Date().toISOString();

      addEvent({
        id: `${data.type}-${now}`,
        timestamp: now,
        agentName: String(data.payload.agentName ?? "system"),
        eventType: data.type,
        message: JSON.stringify(data.payload)
      });

      if (data.type === "agent.completed" && data.payload.agentName) {
        updateStatus({
          name: String(data.payload.agentName),
          status: "COMPLETE",
          lastRunAt: now,
          todayStats: {
            prsAnalyzed: 0,
            issuesFound: 0,
            avgDurationMs: 0
          }
        });
      }

      if (data.type === "analysis.completed") {
        addNotification({
          id: `analysis-${now}`,
          type: "success",
          message: `PR ${data.payload.prId} reviewed`,
          createdAt: now,
          read: false
        });
      }

      if (data.type === "agent.error") {
        addNotification({
          id: `agent-error-${now}`,
          type: "error",
          message: `Agent error: ${data.payload.agentName}`,
          createdAt: now,
          read: false
        });
      }
    };

    return () => {
      socket.close();
    };
  }, [token, addEvent, updateStatus, addNotification]);
}
