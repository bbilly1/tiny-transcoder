import type { Item } from "./api";

export function itemState(item: Item, activeId: number | undefined) {
  return item.state === "transcoding" && item.id !== activeId
    ? "interrupted"
    : item.state;
}

export function processingSeconds(item: Item) {
  return item.started && item.finished
    ? (Date.parse(item.finished) - Date.parse(item.started)) / 1000
    : 0;
}

export function size(bytes: number) {
  const unit = bytes >= 1024 ** 3 ? 3 : bytes >= 1024 ** 2 ? 2 : 1;
  return `${(bytes / 1024 ** unit).toFixed(2)} ${["", "KB", "MB", "GB"][unit]}`;
}

export function duration(seconds: number) {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  return [
    hours && `${hours}h`,
    (minutes || hours) && `${minutes}m`,
    `${Math.floor(seconds % 60)}s`,
  ]
    .filter(Boolean)
    .join(" ");
}

export function time(value: string) {
  const date = new Date(value);
  return date.toDateString() === new Date().toDateString()
    ? date.toLocaleTimeString()
    : date.toLocaleString();
}

export function filename(path: string) {
  return path.split("/").at(-1);
}
