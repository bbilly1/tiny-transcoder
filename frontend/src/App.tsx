import { useQueue } from "./api";
import { Controls } from "./components/Controls";
import { ProgressBar } from "./components/ProgressBar";
import { QueueItem } from "./components/QueueItem";
import { QueueSummary } from "./components/QueueSummary";
import banner from "./img/tt-banner.png";

export default function App() {
  const { queue, busy, error, update } = useQueue();
  const items = queue?.items ?? [];
  const active = items.find((item) => item.id === queue?.progress?.id);
  return (
    <>
      <main className="mx-[4%] my-6 flex-1">
        <header className="mb-6">
          <a href="/">
            <img
              className="mx-auto w-full max-w-100"
              src={banner}
              alt="Tiny Transcoder"
            />
          </a>
        </header>
        {active && queue?.progress && (
          <ProgressBar
            item={active}
            progress={queue.progress}
            receivedAt={queue.receivedAt}
          />
        )}
        <h1 className="mb-3 text-center text-4xl font-bold">Queue</h1>
        <fieldset disabled={busy} className="min-w-0" aria-busy={busy}>
          <div className="grid items-center gap-4 xl:grid-cols-2">
            <div>
              <Controls
                items={items}
                running={!!active}
                continuous={!!queue?.continuous}
                update={update}
              />
              {error && (
                <p role="alert" className="mt-4 text-signal wrap-anywhere">
                  {error}
                </p>
              )}
            </div>
            {items.length > 0 && (
              <QueueSummary items={items} activeId={active?.id} />
            )}
          </div>
          {queue && !items.length && (
            <p className="mt-6 text-center text-signal sm:text-left">
              Queue empty
            </p>
          )}
          <div className="mt-4 grid gap-4 md:grid-cols-2 min-[68.75rem]:grid-cols-3">
            {items.map((item) => (
              <QueueItem
                key={item.id}
                item={item}
                activeId={active?.id}
                update={update}
              />
            ))}
          </div>
        </fieldset>
      </main>
      <footer className="bg-olive p-4 text-center text-sm">
        © Tiny Transcoder – {import.meta.env.VITE_VERSION || "dev"} |{" "}
        <a
          className="underline"
          href="https://github.com/bbilly1/tiny-transcoder"
        >
          GitHub
        </a>{" "}
        |{" "}
        <a
          className="underline"
          href="https://github.com/bbilly1/tiny-transcoder/pkgs/container/tiny-transcoder"
        >
          GHCR
        </a>
      </footer>
    </>
  );
}
