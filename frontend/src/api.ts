import { useCallback, useEffect, useRef, useState } from "react";

export interface Item {
  id: number;
  path: string;
  size: number;
  duration: number;
  state: "pending" | "paused" | "transcoding" | "completed" | "failed";
  added: string;
  started: string | null;
  finished: string | null;
  output_size: number | null;
  error: string | null;
}

export interface Progress {
  seconds: number;
  fps: number;
  speed: number;
  size: number;
}

interface Queue {
  items: Item[];
  progress: Progress | null;
}

export type Update = (
  path: string,
  method: "POST" | "DELETE",
  body?: { path: string } | { action: "pause" | "resume" | "run" },
) => Promise<boolean>;

const url = "/api/queue";

export function useQueue() {
  const [queue, setQueue] = useState<Queue & { receivedAt: number }>();
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(false);
  const [busy, setBusy] = useState(false);
  const pending = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    try {
      const response = await fetch(url, { signal: controller.signal });
      if (!response.ok) throw new Error();
      const data: Queue = await response.json();
      setQueue({ ...data, receivedAt: Date.now() });
      setOffline(false);
    } catch {
      if (!controller.signal.aborted) setOffline(true);
    }
  }, []);

  useEffect(() => {
    const initial = window.setTimeout(refresh, 0);
    const timer = window.setInterval(refresh, 3000);
    return () => {
      window.clearInterval(timer);
      window.clearTimeout(initial);
      pending.current?.abort();
    };
  }, [refresh]);

  const update: Update = async (path, method, body) => {
    setBusy(true);
    setError("");
    try {
      const response = await fetch(url + path, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        const { detail } = await response.json();
        setError(typeof detail === "string" ? detail : "Invalid request");
      }
      return response.ok;
    } catch {
      setError("Queue update failed");
      return false;
    } finally {
      await refresh();
      setBusy(false);
    }
  };

  return {
    queue,
    busy,
    update,
    error: offline ? "Cannot reach the queue. Retrying…" : error,
  };
}
