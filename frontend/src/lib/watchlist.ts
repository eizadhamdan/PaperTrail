// Drop-in API helpers for the watchlist and feedback endpoints.
// Uses the same VITE_API_URL convention as lib/api.ts.
import { apiFetch } from "./http";

const apiBase = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");

export type WatchTopic = {
  id: string;
  query: string;
  label: string | null;
  active: boolean;
  created_at: string;
  last_digest_at: string | null;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(`${apiBase}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    let detail = `Request failed (${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* keep default */
    }
    throw new Error(detail);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export const listWatchTopics = () => request<WatchTopic[]>("/api/watchlist");

export const addWatchTopic = (query: string, label?: string) =>
  request<WatchTopic>("/api/watchlist", {
    method: "POST",
    body: JSON.stringify({ query, label: label || null }),
  });

export const removeWatchTopic = (id: string) =>
  request<void>(`/api/watchlist/${encodeURIComponent(id)}`, { method: "DELETE" });

export const sendFeedback = (
  conversationId: string,
  messageId: number,
  rating: "up" | "down",
  comment?: string,
) =>
  request<{ status: string }>("/api/feedback", {
    method: "POST",
    body: JSON.stringify({
      conversation_id: conversationId,
      message_id: messageId,
      rating,
      comment: comment || null,
    }),
  });
