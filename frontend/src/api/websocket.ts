import type { QuoteItem } from "@/types/api";

const WS_BASE = `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}/ws/quotes`;

export interface WebSocketClient {
  start: () => void;
  stop: () => void;
  isRunning: () => boolean;
}

export function createWebSocket(
  codes: string[],
  onMessage: (quote: QuoteItem) => void,
  onError?: (error: Event) => void,
): WebSocketClient {
  let ws: WebSocket | null = null;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

  function connect() {
    const params = codes.length > 0 ? `?codes=${codes.join(",")}` : "";
    ws = new WebSocket(`${WS_BASE}${params}`);

    ws.onmessage = (event: MessageEvent) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type === "heartbeat") return;
        onMessage(data as QuoteItem);
      } catch {
        // ignore non-JSON messages
      }
    };

    ws.onerror = (event: Event) => {
      if (onError) onError(event);
    };

    ws.onclose = () => {
      // auto-reconnect after 5 seconds
      reconnectTimer = setTimeout(connect, 5000);
    };
  }

  return {
    start() {
      if (ws) return;
      connect();
    },
    stop() {
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
      if (ws) {
        ws.onclose = null; // prevent reconnect
        ws.close();
        ws = null;
      }
    },
    isRunning() {
      return ws !== null && ws.readyState === WebSocket.OPEN;
    },
  };
}
