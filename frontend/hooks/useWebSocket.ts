"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import Cookies from "js-cookie";

interface WSMessage {
  type: string;
  data: unknown;
  timestamp: string;
}

export function useWebSocket(city: string) {
  const wsRef = useRef<WebSocket | null>(null);
  const [lastMessage, setLastMessage] = useState<WSMessage | null>(null);
  const [isConnected, setIsConnected] = useState(false);
  const reconnectTimeout = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const intentionalCloseRef = useRef(false);

  const connect = useCallback(() => {
    const token = Cookies.get("access_token");
    if (!token) return;

    intentionalCloseRef.current = false;

    const configuredBase =
      process.env.NEXT_PUBLIC_WS_URL?.trim() ||
      process.env.NEXT_PUBLIC_API_URL?.trim();

    if (!configuredBase) {
      console.warn(
        "Live WebSocket is not configured. Set NEXT_PUBLIC_WS_URL to the Render backend URL."
      );
      setIsConnected(false);
      return;
    }

    const wsBase = configuredBase
      .replace(/^https:/i, "wss:")
      .replace(/^http:/i, "ws:")
      .replace(/\/$/, "");
    const url = `${wsBase}/api/v1/ws/live/${encodeURIComponent(city)}?token=${encodeURIComponent(token)}`;

    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => setIsConnected(true);
    ws.onclose = () => {
      setIsConnected(false);
      if (intentionalCloseRef.current) {
        return;
      }
      reconnectTimeout.current = setTimeout(connect, 5000);
    };
    ws.onerror = () => ws.close();
    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data) as WSMessage;
        setLastMessage(msg);
      } catch {}
    };

    const heartbeat = setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) ws.send("ping");
    }, 30000);

    return () => {
      intentionalCloseRef.current = true;
      clearInterval(heartbeat);
      ws.close();
    };
  }, [city]);

  useEffect(() => {
    const cleanup = connect();
    return () => {
      intentionalCloseRef.current = true;
      clearTimeout(reconnectTimeout.current);
      cleanup?.();
    };
  }, [connect]);

  return { lastMessage, isConnected };
}
