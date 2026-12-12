import { useCallback, useEffect, useState } from "react";
import {
  getConversation,
  listConversations,
  removeConversation,
  type ConversationSummary,
  type StoredMessage,
} from "../lib/api";

type UseConversationsOptions = {
  onError: (message: string) => void;
  onApiUnavailable: () => void;
};

export function useConversations({
  onError,
  onApiUnavailable,
}: UseConversationsOptions) {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [isLoadingConversation, setIsLoadingConversation] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    listConversations()
      .then((saved) => {
        if (mounted) setConversations(saved);
      })
      .catch((caught: unknown) => {
        if (!mounted) return;
        onApiUnavailable();
        onError(
          caught instanceof Error
            ? caught.message
            : "Could not load saved conversations.",
        );
      });
    return () => {
      mounted = false;
    };
  }, [onApiUnavailable, onError]);

  const upsertConversation = useCallback((conversation: ConversationSummary) => {
    setConversations((current) => [
      conversation,
      ...current.filter(({ id }) => id !== conversation.id),
    ]);
  }, []);

  async function openConversation(
    id: string,
    onOpened: (messages: StoredMessage[], conversationId: string) => void,
  ) {
    if (isLoadingConversation) return;
    setIsLoadingConversation(true);
    try {
      const conversation = await getConversation(id);
      setActiveId(conversation.id);
      onOpened(conversation.messages, conversation.id);
    } catch (caught) {
      onError(
        caught instanceof Error
          ? caught.message
          : "Could not load this conversation.",
      );
    } finally {
      setIsLoadingConversation(false);
    }
  }

  async function deleteConversation(id: string): Promise<boolean> {
    if (deletingId || isLoadingConversation) return false;
    const conversation = conversations.find((item) => item.id === id);
    if (!conversation || !window.confirm(`Delete "${conversation.title}"?`))
      return false;
    setDeletingId(id);
    try {
      await removeConversation(id);
      setConversations((current) => current.filter((item) => item.id !== id));
      if (activeId === id) {
        setActiveId(null);
      }
      return true;
    } catch (caught) {
      onError(
        caught instanceof Error
          ? caught.message
          : "Could not delete this conversation.",
      );
      return false;
    } finally {
      setDeletingId(null);
    }
  }

  function startConversation() {
    if (isLoadingConversation || deletingId) return false;
    setActiveId(null);
    return true;
  }

  return {
    conversations,
    activeId,
    setActiveId,
    isLoadingConversation,
    deletingId,
    upsertConversation,
    openConversation,
    deleteConversation,
    startConversation,
  };
}
