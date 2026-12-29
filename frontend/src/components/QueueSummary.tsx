import type { Item } from "../api";
import { duration, itemState, processingSeconds, size } from "../format";

export function QueueSummary({
  items,
  activeId,
}: {
  items: Item[];
  activeId: number | undefined;
}) {
  const counts = {
    completed: 0,
    transcoding: 0,
    pending: 0,
    paused: 0,
    failed: 0,
    interrupted: 0,
  };
  let input = 0;
  let output = 0;
  let video = 0;
  let processing = 0;
  let knownDuration = true;

  for (const item of items) {
    const state = itemState(item, activeId);
    counts[state]++;
    if (state !== "completed") continue;

    if (item.output_size !== null) {
      input += item.size;
      output += item.output_size;
    }
    if (!item.duration) knownDuration = false;
    video += item.duration;
    processing += processingSeconds(item);
  }

  const saved = input - output;
  const row = "flex flex-wrap justify-center gap-x-5 sm:justify-start";
  return (
    <section aria-label="Queue summary" className="text-sm leading-6">
      <p className={row}>
        <strong className="text-sage">
          {counts.completed}/{items.length} completed
        </strong>
        {counts.transcoding > 0 && <span>{counts.transcoding} running</span>}
        {counts.pending > 0 && <span>{counts.pending} pending</span>}
        {counts.paused > 0 && <span>{counts.paused} paused</span>}
        {counts.failed > 0 && (
          <span className="text-signal">{counts.failed} failed</span>
        )}
        {counts.interrupted > 0 && (
          <span className="text-signal">{counts.interrupted} interrupted</span>
        )}
      </p>
      {input > 0 && (
        <p className={row}>
          <span>
            {size(input)} → {size(output)}
          </span>
          <span className={saved < 0 ? "text-signal" : "text-sage"}>
            {size(Math.abs(saved))} {saved < 0 ? "larger" : "saved"} (
            {((100 * Math.abs(saved)) / input).toFixed(1)}%)
          </span>
        </p>
      )}
      {counts.completed > 0 && (
        <p className={row}>
          {knownDuration && <span>{duration(video)} video</span>}
          <span>{duration(processing)} processing</span>
          {knownDuration && processing > 0 && (
            <span>{(video / processing).toFixed(1)}× average</span>
          )}
        </p>
      )}
    </section>
  );
}
