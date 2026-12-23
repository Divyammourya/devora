/** Subscribes to a task's agent event stream. */

import { useCallback, useEffect, useRef, useState } from "react";

import { taskSocketUrl } from "../api";
import type { AgentEvent } from "../types";

interface StreamState {
  events: AgentEvent[];
  connected: boolean;
  clear: () => void;
}

export function useTaskStream(taskId: number | null): StreamState {
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const socketRef = useRef<WebSocket | null>(null);
  const [connected, setConnected] = useState(false);

  const clear = useCallback(() => setEvents([]), []);

  useEffect(() => {
    if (taskId === null) return;
    const socket = new WebSocket(taskSocketUrl(taskId));
    socketRef.current = socket;

    socket.onopen = () => setConnected(true);
    socket.onclose = () => setConnected(false);
    socket.onerror = () => setConnected(false);
    socket.onmessage = (message: MessageEvent<string>) => {
      try {
        const event = JSON.parse(message.data) as AgentEvent;
        if (event.type === "ping") return;
        setEvents((current) => [...current, event]);
      } catch {
        // ignore malformed frames rather than breaking the stream
      }
    };

    return () => {
      socket.close();
      socketRef.current = null;
      setConnected(false);
    };
  }, [taskId]);

  return { events, connected, clear };
}
