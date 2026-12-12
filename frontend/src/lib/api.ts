export type ChatTurn = {
  role: "user" | "assistant";
  content: string;
};

export type VectorSource = {
  paper_id: string;
  title: string | null;
  published: string | null;
  excerpt: string;
};

export type RetrievalTrace = {
  request_id?: string | null;
  route?: "graph" | "semantic" | "hybrid" | null;
  route_reason?: string | null;
  attempt?: number;
  graph_queries: {
    kind: string;
    tool?: string | null;
    cypher?: string | null;
    result_count: number;
    parameters?: Record<string, unknown> | null;
    error?: string | null;
  }[];
  attempts?: {
    attempt: number;
    query: string;
    route?: string | null;
    route_reason?: string | null;
    retrieved_ids: string[];
    scores: { paper_id: string; score: number | null }[];
    grade: {
      sufficient?: boolean;
      missing_facets?: string[];
      rewritten_query?: string | null;
    };
    errors: { tool: string; error: string }[];
  }[];
  grade?: {
    sufficient?: boolean;
    missing_facets?: string[];
    rewritten_query?: string | null;
  } | null;
  errors?: { tool: string; error: string }[];
  llm_usage?: {
    node: string;
    model: string;
    prompt_tokens: number | null;
    response_tokens: number | null;
    total_tokens: number | null;
  }[];
  claim_verification_enabled?: boolean;
  citation_ids?: string[];
  claim_verification?: {
    claim_index: number;
    status: "supported" | "unsupported" | "uncertain" | "skipped";
    explanation: string;
  }[];
  abstained?: boolean;
  graph_result_count: number;
  graph_records: Record<string, unknown>[];
  graph_results_truncated: boolean;
  vector_hit_count: number;
  vector_sources: VectorSource[];
  fused_candidate_count?: number;
  reranked_papers?: {
    paper_id: string;
    title: string;
    score: number;
  }[];
};

export type StoredMessage = ChatTurn & {
  id: number;
  created_at: string;
  retrieval: RetrievalTrace | null;
};

export type ConversationSummary = {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
};

export type ConversationDetail = ConversationSummary & {
  messages: StoredMessage[];
};

export type ChatResponse = {
  conversation: ConversationSummary;
  answer: string;
  retrieval: RetrievalTrace;
  user_message: StoredMessage;
  assistant_message: StoredMessage;
};

export type ApiHealth = {
  apiAvailable: boolean;
  graphAvailable: boolean;
};

export type GeminiModel = {
  id: string;
  display_name: string;
};

export type GeminiModelCatalog = {
  default_model: string;
  models: GeminiModel[];
};

export class ApiRequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiRequestError";
  }
}

const apiBase = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");

export async function checkApi(): Promise<ApiHealth> {
  try {
    const response = await fetch(`${apiBase}/api/health`);
    if (!response.ok) {
      return { apiAvailable: false, graphAvailable: false };
    }
    const result = (await response.json()) as {
      knowledge_graph_available?: boolean;
    };
    return {
      apiAvailable: true,
      graphAvailable: result.knowledge_graph_available === true,
    };
  } catch {
    return { apiAvailable: false, graphAvailable: false };
  }
}

export async function getGeminiModels(): Promise<GeminiModelCatalog> {
  const response = await fetch(`${apiBase}/api/models`);
  if (!response.ok) throw new Error("Could not load available Gemini models.");
  return (await response.json()) as GeminiModelCatalog;
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const response = await fetch(`${apiBase}/api/conversations`);
  if (!response.ok) throw new Error("Could not load saved conversations.");
  return (await response.json()) as ConversationSummary[];
}

export async function createConversation(): Promise<ConversationSummary> {
  const response = await fetch(`${apiBase}/api/conversations`, {
    method: "POST",
  });
  if (!response.ok) throw new Error("Could not create a conversation.");
  return (await response.json()) as ConversationSummary;
}

export async function getConversation(
  conversationId: string,
): Promise<ConversationDetail> {
  const response = await fetch(
    `${apiBase}/api/conversations/${encodeURIComponent(conversationId)}`,
  );
  if (!response.ok) throw new Error("Could not load this conversation.");
  return (await response.json()) as ConversationDetail;
}

export async function removeConversation(
  conversationId: string,
): Promise<void> {
  const response = await fetch(
    `${apiBase}/api/conversations/${encodeURIComponent(conversationId)}`,
    { method: "DELETE" },
  );
  if (!response.ok) throw new Error("Could not delete this conversation.");
}

export async function sendChatMessage(
  message: string,
  conversationId: string,
  modelId: string,
  retry = false,
): Promise<ChatResponse> {
  const response = await fetch(`${apiBase}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      conversation_id: conversationId,
      model_id: modelId || undefined,
      retry,
    }),
  });

  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as {
      detail?: string;
    } | null;
    throw new ApiRequestError(
      payload?.detail ?? "Could not reach the PaperTrail API.",
      response.status,
    );
  }

  return (await response.json()) as ChatResponse;
}
