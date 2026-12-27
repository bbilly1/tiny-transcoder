import { useEffect, useReducer, useState } from "react";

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
  id: number;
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
  const [adding, setAdding] = useState(false);
  const [revision, refresh] = useReducer((n: number) => n + 1, 0);

  useEffect(() => {
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number;

    async function poll() {
      try {
        const response = await fetch(url, { signal });
        if (!response.ok) throw new Error();
        const data: Queue = await response.json();
        if (signal.aborted) return;
        setQueue({ ...data, receivedAt: Date.now() });
        setOffline(false);
        if (!data.progress) return;
      } catch {
        if (signal.aborted) return;
        setOffline(true);
      }
      timer = window.setTimeout(poll, 3000);
    }

    void poll();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [revision]);

  const update: Update = async (path, method, body) => {
    const setPending = body && "path" in body ? setAdding : setBusy;
    setPending(true);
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
      refresh();
      setPending(false);
    }
  };

  return {
    queue,
    busy,
    adding,
    update,
    error: offline ? "Cannot reach the queue. Retrying…" : error,
  };
}
