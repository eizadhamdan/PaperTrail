import { parseSseChunk } from "./sse";
import { apiFetch } from "./http";

export type ChatTurn = {
  role: "user" | "assistant";
  content: string;
};

export type WorkflowMode =
  | "auto"
  | "general"
  | "research"
  | "documents"
  | "data"
  | "web";

export const DECISION_MODELS = [
  { id: "gemini-decision-1", display_name: "Gemini Decision 1" },
  { id: "gemini-decision-2", display_name: "Gemini Decision 2" },
] as const;

export type DecisionModelId = (typeof DECISION_MODELS)[number]["id"];

export type VectorSource = {
  paper_id: string;
  title: string | null;
  published: string | null;
  excerpt: string;
};

export type RetrievalTrace = {
  request_id?: string | null;
  agent_mode?: "router" | "react";
  workflow?: string | null;
  task_type?: string | null;
  decision_trace?: Record<string, unknown> | null;
  answer_basis?: string | null;
  sources?: Record<string, unknown>[];
  standalone_query?: string | null;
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
  tool_calls?: {
    step: number;
    tool: string;
    arguments: Record<string, unknown>;
    result_count: number;
    duration_ms: number;
    error?: string | null;
  }[];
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

export type AgentProgressEvent = {
  type: "node_start" | "node_end";
  node: string;
  attempt: number;
  duration_ms?: number;
  detail?: {
    route?: string | null;
    candidate_count?: number;
    sufficient?: boolean;
    rewritten_query?: string;
  };
};

export type ChatStreamEvent =
  | { event: "progress"; data: AgentProgressEvent }
  | {
      event: "tool_call";
      data: NonNullable<RetrievalTrace["tool_calls"]>[number];
    }
  | { event: "result"; data: ChatResponse }
  | { event: "error"; data: { status: number; detail: string } };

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

export type Workspace = {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
};

export type KnowledgeDocument = {
  id: string;
  workspace_id: string;
  source_type: string;
  title: string;
  file_name: string | null;
  mime_type: string | null;
  status: "queued" | "processing" | "indexed" | "failed";
  storage_path: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  job_id?: string;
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

export async function listWorkspaces(): Promise<Workspace[]> {
  const response = await apiFetch(`${apiBase}/api/workspaces`);
  if (!response.ok) throw new Error("Could not load workspaces.");
  return (await response.json()) as Workspace[];
}

export async function listDocuments(
  workspaceId?: string,
): Promise<KnowledgeDocument[]> {
  const query = workspaceId
    ? `?workspace_id=${encodeURIComponent(workspaceId)}`
    : "";
  const response = await apiFetch(`${apiBase}/api/documents${query}`);
  if (!response.ok) throw new Error("Could not load documents.");
  return (await response.json()) as KnowledgeDocument[];
}

export async function uploadDocument(
  workspaceId: string,
  file: File,
): Promise<KnowledgeDocument> {
  const form = new FormData();
  form.append("file", file);
  const response = await apiFetch(
    `${apiBase}/api/documents?workspace_id=${encodeURIComponent(workspaceId)}`,
    { method: "POST", body: form },
  );
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as {
      detail?: string;
    } | null;
    throw new ApiRequestError(
      payload?.detail ?? "Could not upload the document.",
      response.status,
    );
  }
  return (await response.json()) as KnowledgeDocument;
}

export async function deleteDocument(documentId: string): Promise<void> {
  const response = await apiFetch(
    `${apiBase}/api/documents/${encodeURIComponent(documentId)}`,
    { method: "DELETE" },
  );
  if (!response.ok) throw new Error("Could not delete the document.");
}

const apiBase = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");

export async function checkApi(): Promise<ApiHealth> {
  try {
    const response = await apiFetch(`${apiBase}/api/health`);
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
  const response = await apiFetch(`${apiBase}/api/models`);
  if (!response.ok) throw new Error("Could not load available Gemini models.");
  return (await response.json()) as GeminiModelCatalog;
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const response = await apiFetch(`${apiBase}/api/conversations`);
  if (!response.ok) throw new Error("Could not load saved conversations.");
  return (await response.json()) as ConversationSummary[];
}

export async function createConversation(): Promise<ConversationSummary> {
  const response = await apiFetch(`${apiBase}/api/conversations`, {
    method: "POST",
  });
  if (!response.ok) throw new Error("Could not create a conversation.");
  return (await response.json()) as ConversationSummary;
}

export async function getConversation(
  conversationId: string,
): Promise<ConversationDetail> {
  const response = await apiFetch(
    `${apiBase}/api/conversations/${encodeURIComponent(conversationId)}`,
  );
  if (!response.ok) throw new Error("Could not load this conversation.");
  return (await response.json()) as ConversationDetail;
}

export async function removeConversation(
  conversationId: string,
): Promise<void> {
  const response = await apiFetch(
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
  agentMode?: "router" | "react",
  mode: WorkflowMode = "auto",
  workspaceId?: string,
  decisionModelId?: DecisionModelId,
): Promise<ChatResponse> {
  const response = await apiFetch(`${apiBase}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      conversation_id: conversationId,
      model_id: modelId || undefined,
      agent_mode: agentMode,
      mode,
      workspace_id: workspaceId,
      decision_model_id: decisionModelId,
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

export async function streamChatMessage(
  question: string,
  conversationId: string,
  modelId: string,
  retry: boolean,
  onEvent: (event: ChatStreamEvent) => void,
  signal: AbortSignal,
  agentMode?: "router" | "react",
  mode: WorkflowMode = "auto",
  workspaceId?: string,
  decisionModelId?: DecisionModelId,
): Promise<ChatResponse> {
  const response = await apiFetch(`${apiBase}/api/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify({
      message: question,
      conversation_id: conversationId,
      model_id: modelId || undefined,
      agent_mode: agentMode,
      mode,
      workspace_id: workspaceId,
      decision_model_id: decisionModelId,
      retry,
    }),
    signal,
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
  if (!response.body) {
    throw new ApiRequestError(
      "The PaperTrail API returned an empty stream.",
      502,
    );
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let result: ChatResponse | undefined;

  function dispatch(events: { event: string; data: string }[]) {
    for (const parsed of events) {
      let data: unknown;
      try {
        data = JSON.parse(parsed.data);
      } catch {
        throw new ApiRequestError(
          "The PaperTrail API returned invalid stream data.",
          502,
        );
      }

      if (parsed.event === "progress") {
        onEvent({
          event: "progress",
          data: data as AgentProgressEvent,
        });
      } else if (parsed.event === "result") {
        result = data as ChatResponse;
        onEvent({ event: "result", data: result });
      } else if (parsed.event === "tool_call") {
        onEvent({
          event: "tool_call",
          data: data as NonNullable<RetrievalTrace["tool_calls"]>[number],
        });
      } else if (parsed.event === "error") {
        const error = data as { status?: number; detail?: string };
        throw new ApiRequestError(
          error.detail ?? "The research query could not be completed.",
          error.status ?? 500,
        );
      }
    }
  }

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parsed = parseSseChunk(buffer);
      buffer = parsed.rest;
      dispatch(parsed.events);
    }
    buffer += decoder.decode();
    const parsed = parseSseChunk(`${buffer}\n\n`);
    dispatch(parsed.events);
  } finally {
    reader.releaseLock();
  }

  if (!result) {
    throw new ApiRequestError(
      "The PaperTrail stream ended without a result.",
      502,
    );
  }
  return result;
}
