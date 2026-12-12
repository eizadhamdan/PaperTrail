import type { ChatTurn, RetrievalTrace } from "../lib/api";

export type Message = ChatTurn & {
  id: number | string;
  created_at: string;
  retrieval?: RetrievalTrace | null;
};
