import { useRef, useState } from "react";
import {
  ApiRequestError,
  createConversation,
  sendChatMessage,
  type ConversationSummary,
  type StoredMessage,
} from "../lib/api";
import type { Message } from "./types";

type UseChatOptions = {
  activeId: string | null;
  setActiveId: (id: string | null) => void;
  selectedModel: string;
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
  upsertConversation,
  setApiOnline,
  setGraphAvailable,
  onError,
}: UseChatOptions) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [failedMessage, setFailedMessage] = useState<FailedMessage | null>(
    null,
  );
  const pendingId = useRef<string | number | null>(null);

  function clearChat() {
    setMessages([]);
    setDraft("");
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
    setIsSending(true);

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
      const response = await sendChatMessage(
        question,
        conversationId,
        selectedModel,
        retryStoredMessage,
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
      onError(
        caught instanceof Error
          ? caught.message
          : "Something went wrong while contacting PaperTrail.",
      );
      if (caught instanceof ApiRequestError) {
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
      setIsSending(false);
    }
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
    failedMessage,
    sendMessage,
    dismissFailed,
    submitDraft,
    clearChat,
    loadMessages,
  };
}
