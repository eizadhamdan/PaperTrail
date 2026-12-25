import { useEffect, useRef, useState } from "react";
import {
  ApiRequestError,
  createConversation,
  streamChatMessage,
  type AgentProgressEvent,
  type ConversationSummary,
  type DecisionModelId,
  type StoredMessage,
  type WorkflowMode,
} from "../lib/api";
import type { Message } from "./types";

type UseChatOptions = {
  activeId: string | null;
  setActiveId: (id: string | null) => void;
  selectedModel: string;
  selectedDecisionModel: DecisionModelId;
  selectedMode: WorkflowMode;
  selectedWorkspace: string | null;
  upsertConversation: (conversation: ConversationSummary) => void;
  setApiOnline: (online: boolean | null) => void;
  setGraphAvailable: (available: boolean | null) => void;
  onError: (message: string) => void;
};

type FailedMessage = {
  content: string;
  conversationId: string | null;
};

export function useChat({
  activeId,
  setActiveId,
  selectedModel,
  selectedDecisionModel,
  selectedMode,
  selectedWorkspace,
  upsertConversation,
  setApiOnline,
  setGraphAvailable,
  onError,
}: UseChatOptions) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [progress, setProgress] = useState<AgentProgressEvent[]>([]);
  const [failedMessage, setFailedMessage] = useState<FailedMessage | null>(
    null,
  );
  const pendingId = useRef<string | number | null>(null);
  const abortController = useRef<AbortController | null>(null);

  useEffect(
    () => () => {
      abortController.current?.abort();
    },
    [],
  );

  function clearChat() {
    abortController.current?.abort();
    abortController.current = null;
    setMessages([]);
    setDraft("");
    setProgress([]);
    setFailedMessage(null);
    pendingId.current = null;
  }

  function dismissFailed() {
    setFailedMessage(null);
    pendingId.current = null;
  }

  async function sendMessage(content: string, retry = false) {
    const question = content.trim();
    if (!question || isSending) return;
    setDraft("");
    onError("");
    setFailedMessage(null);
    setProgress([]);
    setIsSending(true);
    const controller = new AbortController();
    abortController.current = controller;

    let conversationId = retry ? failedMessage?.conversationId ?? null : activeId;
    let pendingMessageId = pendingId.current;
    if (!retry || !pendingMessageId) {
      pendingMessageId = `pending-${crypto.randomUUID()}`;
      pendingId.current = pendingMessageId;
    }
    const pendingMessage: Message = {
      id: pendingMessageId,
      role: "user",
      content: question,
      created_at: new Date().toISOString(),
    };

    try {
      if (!conversationId) {
        const conversation = await createConversation();
        conversationId = conversation.id;
        setActiveId(conversation.id);
        upsertConversation(conversation);
      }
      setMessages((current) =>
        current.some(({ id }) => id === pendingMessageId)
          ? current
          : [...current, pendingMessage],
      );
      const retryStoredMessage = Boolean(
        retry && failedMessage?.conversationId,
      );
      const response = await streamChatMessage(
        question,
        conversationId,
        selectedModel,
        retryStoredMessage,
        (event) => {
          if (event.event === "progress") {
            setProgress((current) => [...current, event.data]);
          }
        },
        controller.signal,
        undefined,
        selectedMode,
        selectedWorkspace ?? undefined,
        selectedDecisionModel,
      );
      upsertConversation(response.conversation);
      setMessages((current) => [
        ...current.filter(({ id }) => id !== pendingMessageId),
        response.user_message,
        response.assistant_message,
      ]);
      pendingId.current = null;
      setApiOnline(true);
      setGraphAvailable(true);
    } catch (caught) {
      setFailedMessage({ content: question, conversationId });
      const wasAborted =
        caught instanceof DOMException && caught.name === "AbortError";
      onError(
        wasAborted
          ? "Stopped waiting for the response. The query may continue on the server."
          : caught instanceof Error
            ? caught.message
            : "Something went wrong while contacting PaperTrail.",
      );
      if (wasAborted) {
        return;
      } else if (caught instanceof ApiRequestError) {
        setApiOnline(true);
        if (
          caught.status === 503 &&
          caught.message.toLowerCase().includes("knowledge graph")
        ) {
          setGraphAvailable(false);
        }
      } else {
        setApiOnline(false);
      }
    } finally {
      if (abortController.current === controller) {
        abortController.current = null;
      }
      setIsSending(false);
    }
  }

  function stopGenerating() {
    abortController.current?.abort();
  }

  function submitDraft() {
    void sendMessage(draft);
  }

  function loadMessages(
    savedMessages: StoredMessage[],
    conversationId: string,
  ) {
    setMessages(savedMessages);
    setDraft("");
    const lastMessage = savedMessages[savedMessages.length - 1];
    pendingId.current = lastMessage?.role === "user" ? lastMessage.id : null;
    setFailedMessage(
      lastMessage?.role === "user"
        ? { content: lastMessage.content, conversationId }
        : null,
    );
  }

  return {
    messages,
    setMessages,
    draft,
    setDraft,
    isSending,
    progress,
    failedMessage,
    sendMessage,
    stopGenerating,
    dismissFailed,
    submitDraft,
    clearChat,
    loadMessages,
  };
}
