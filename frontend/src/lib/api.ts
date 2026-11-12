import type { HistoryEntry, ServerConfig } from "./types";

export async function fetchConfig(): Promise<ServerConfig> {
  const r = await fetch("/api/config");
  if (!r.ok) throw new Error(`config: ${r.status}`);
  return r.json();
}

export async function fetchHistory(userId: string): Promise<{ sessions: HistoryEntry[]; streak_days: number }> {
  const r = await fetch(`/api/history?user_id=${encodeURIComponent(userId)}`);
  if (!r.ok) throw new Error(`history: ${r.status}`);
  return r.json();
}

/** Stable anonymous id per browser so progress persists between visits. */
export function getUserId(): string {
  const KEY = "speech-coach:user-id";
  let id = localStorage.getItem(KEY);
  if (!id) {
    id = "u-" + Math.random().toString(36).slice(2, 10);
    localStorage.setItem(KEY, id);
  }
  return id;
}
