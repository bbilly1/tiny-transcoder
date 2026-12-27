import { useState } from "react";
import type { Item, Update } from "../api";
import { duration, filename, size, time } from "../format";

const colors = {
  pending: "border-olive",
  paused: "border-panel",
  transcoding: "bg-panel border-white",
  completed: "border-sage",
  failed: "border-signal",
};

export function QueueItem({
  item,
  running,
  update,
}: {
  item: Item;
  running: boolean;
  update: Update;
}) {
  const [confirm, setConfirm] = useState(false);
  const path = "/" + item.id;
  const change =
    item.output_size !== null && item.size
      ? 100 * (item.output_size / item.size - 1)
      : null;
  const canRun = item.state !== "completed" && item.state !== "transcoding";
  return (
    <article
      className={`flex min-w-0 flex-col border-2 p-4 wrap-anywhere ${colors[item.state]}`}
    >
      <p className="text-sm">ID: {item.id}</p>
      <h2 className="mb-4 text-lg font-bold" title={item.path}>
        {filename(item.path)}
      </h2>
      <p>
        <span className="text-sage">{duration(item.duration)}</span> |{" "}
        <span className="text-sage">{size(item.size)}</span>
        {item.output_size !== null && (
          <>
            {" "}
            to <span className="text-sage">{size(item.output_size)}</span>
          </>
        )}
        {change !== null && (
          <span className={change > 0 ? "text-signal" : ""}>
            {" "}
            ({change > 0 && "+"}
            {change.toFixed(2)}%)
          </span>
        )}
      </p>
      <p>State: {item.state}</p>
      <p>Added: {time(item.added)}</p>
      {item.started && (
        <p>
          Processing: {time(item.started)}
          {item.finished && (
            <>
              {" "}
              – {time(item.finished)} |{" "}
              {duration(
                (Date.parse(item.finished) - Date.parse(item.started)) / 1000,
              )}
            </>
          )}
        </p>
      )}
      {item.error && (
        <p className="text-signal whitespace-pre-wrap">{item.error}</p>
      )}
      <div className="mt-auto flex flex-wrap gap-2 pt-3">
        {confirm ? (
          <>
            <button
              className="btn danger"
              onClick={() => update(path, "DELETE")}
            >
              {item.state === "transcoding" ? "Stop and delete" : "Confirm"}
            </button>
            <button className="btn" onClick={() => setConfirm(false)}>
              Cancel
            </button>
          </>
        ) : (
          <>
            <button className="btn" onClick={() => setConfirm(true)}>
              Delete
            </button>
            {canRun && (
              <button
                className="btn"
                disabled={running}
                onClick={() => update(path, "POST", { action: "run" })}
              >
                {item.state === "failed" ? "Retry" : "Run"}
              </button>
            )}
            {item.state === "pending" && (
              <button
                className="btn"
                onClick={() => update(path, "POST", { action: "pause" })}
              >
                Pause
              </button>
            )}
            {item.state === "paused" && (
              <button
                className="btn"
                onClick={() => update(path, "POST", { action: "resume" })}
              >
                Resume
              </button>
            )}
          </>
        )}
      </div>
    </article>
  );
}
