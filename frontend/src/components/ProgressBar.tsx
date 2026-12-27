import type { Item, Progress } from "../api";
import { duration, filename, size } from "../format";

export function ProgressBar({
  item,
  progress,
  receivedAt,
}: {
  item: Item;
  progress: Progress;
  receivedAt: number;
}) {
  const ratio = item.duration
    ? Math.min(1, progress.seconds / item.duration)
    : 0;
  const percent = (100 * ratio).toFixed(1);
  const remaining =
    progress.speed > 0 ? (item.duration * (1 - ratio)) / progress.speed : 0;
  return (
    <section className="mb-6 text-center wrap-anywhere">
      <p>{filename(item.path)}</p>
      <p className="min-h-10 text-sm leading-5 sm:min-h-5">
        ETA:{" "}
        {ratio === 1 ? (
          "finishing"
        ) : ratio > 0.03 && remaining > 0 ? (
          <>
            {duration(remaining)} at{" "}
            {new Date(receivedAt + remaining * 1000).toLocaleTimeString()}
            {progress.size > 0 && (
              <span className="block sm:inline">
                <span className="hidden sm:inline"> – </span>
                Final size: {size(progress.size / ratio)}
              </span>
            )}
          </>
        ) : (
          "calculating"
        )}
      </p>
      <div
        className="relative mt-2 bg-sage text-sm font-bold text-white text-shadow-md"
        role="progressbar"
        aria-label="Transcoding"
        aria-valuenow={item.duration ? 100 * ratio : undefined}
      >
        <div
          className="absolute inset-y-0 bg-olive"
          style={{ width: percent + "%" }}
        />
        <div className="relative py-1">
          {item.duration ? percent + "%" : duration(progress.seconds)} |{" "}
          {progress.fps.toFixed(1)} fps | {progress.speed}x speed
        </div>
      </div>
    </section>
  );
}
