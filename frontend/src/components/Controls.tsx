import { useState } from "react";
import type { Item, Update } from "../api";
import add from "../img/tt-icon-add.svg";
import pause from "../img/tt-icon-pause.svg";
import play from "../img/tt-icon-play.svg";
import remove from "../img/tt-icon-delete.svg";

function Icon({
  label,
  icon,
  expanded,
  disabled,
  onClick,
}: {
  label: string;
  icon: string;
  expanded?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      className="size-12 shrink-0"
      title={label}
      aria-label={label}
      aria-expanded={expanded}
      disabled={disabled}
      onClick={onClick}
    >
      <span
        className={`block size-full mask-contain mask-center mask-no-repeat hover:bg-sage ${expanded ? "bg-sage" : "bg-olive"}`}
        style={{ maskImage: `url("${icon}")` }}
      />
    </button>
  );
}

export function Controls({
  items,
  running,
  continuous,
  update,
}: {
  items: Item[];
  running: boolean;
  continuous: boolean;
  update: Update;
}) {
  const [panel, setPanel] = useState<"add" | "delete" | null>(null);
  const [path, setPath] = useState("");
  const [adding, setAdding] = useState(false);
  const [filter, setFilter] = useState("all");

  return (
    <div className="flex min-h-30 flex-wrap content-start items-center justify-center gap-y-4 sm:min-h-18 sm:flex-nowrap sm:justify-start">
      <Icon
        label="Add to queue"
        icon={add}
        expanded={panel === "add"}
        onClick={() => setPanel(panel === "add" ? null : "add")}
      />
      {panel === "add" && (
        <form
          className="order-last flex w-full max-w-2xl min-w-0 gap-2 sm:order-none sm:mx-3 sm:flex-1"
          onSubmit={async (event) => {
            event.preventDefault();
            setAdding(true);
            if (await update("", "POST", { path })) setPath("");
            setAdding(false);
          }}
        >
          <input
            className="h-12 min-w-0 flex-1 border border-olive bg-panel p-3 placeholder:text-white/80"
            aria-label="File or folder path"
            placeholder="Path to folder or file…"
            disabled={adding}
            value={path}
            onChange={(e) => setPath(e.target.value)}
            required
          />
          <button className="btn" disabled={adding}>
            {adding ? "Adding…" : "Add"}
          </button>
        </form>
      )}
      {!running && items.some((item) => item.state === "pending") && (
        <Icon
          label="Start queue"
          icon={play}
          onClick={() => update("/start", "POST")}
        />
      )}
      {running && (
        <Icon
          label={
            continuous
              ? "Pause queue after current transcode"
              : "Stopping after current transcode"
          }
          icon={pause}
          disabled={!continuous}
          onClick={() => update("/pause", "POST")}
        />
      )}
      {items.length > 0 && (
        <Icon
          label="Delete queue"
          icon={remove}
          disabled={adding}
          expanded={panel === "delete"}
          onClick={() => setPanel(panel === "delete" ? null : "delete")}
        />
      )}
      {panel === "delete" && items.length > 0 && (
        <div className="flex min-h-12 w-full gap-2 sm:ml-3 sm:w-auto">
          <select
            className="bg-panel p-2"
            aria-label="Items to delete"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            {["all", "pending", "paused", "completed", "failed"].map(
              (state) => (
                <option key={state}>{state}</option>
              ),
            )}
          </select>
          <button
            className="btn danger"
            onClick={async () => {
              if (await update("?state=" + filter, "DELETE")) setPanel(null);
            }}
          >
            {running && filter === "all"
              ? "Stop and delete all"
              : "Delete " + filter}
          </button>
        </div>
      )}
    </div>
  );
}
