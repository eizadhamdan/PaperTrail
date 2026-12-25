import { useEffect, useRef } from "react";
import { Atom } from "lucide-react";
import type { Message } from "../../hooks/types";
import type { AgentProgressEvent } from "../../lib/api";
import { Banner } from "../ui/Banner";
import { AgentProgress } from "./AgentProgress";
import { MessageBubble } from "./MessageBubble";

type MessageListProps = {
  messages: Message[];
  isSending: boolean;
  progress: AgentProgressEvent[];
  isLoadingConversation: boolean;
  error: string | null;
  retryAvailable: boolean;
  onRetry: () => void;
  onDismissError: () => void;
  conversationId: string | null;
};

export function MessageList({
  messages,
  isSending,
  progress,
  isLoadingConversation,
  error,
  retryAvailable,
  onRetry,
  onDismissError,
  conversationId,
}: MessageListProps) {
  const answerStartRef = useRef<HTMLElement | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const lastAssistantId = [...messages]
    .reverse()
    .find((message) => message.role === "assistant")?.id;

  useEffect(() => {
    if (lastAssistantId !== undefined) {
      answerStartRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    }
  }, [lastAssistantId]);

  useEffect(() => {
    if (isSending) endRef.current?.scrollIntoView({ block: "end" });
  }, [isSending]);

  return (
    <section className="message-thread" aria-live="polite">
      <div className="thread-intro">
        <span className="thread-rule" />
        <span>RESEARCH CONVERSATION</span>
        <span className="thread-rule" />
      </div>
      {messages.map((message) => (
        <MessageBubble
          key={message.id}
          message={message}
          conversationId={conversationId}
          answerRef={
            message.role === "assistant" &&
            message.id === lastAssistantId
              ? (node) => {
                  answerStartRef.current = node;
                }
              : undefined
          }
        />
      ))}
      {isLoadingConversation && (
        <div className="loading-indicator" role="status">
          Loading conversation…
        </div>
      )}
      {isSending && (
        <article className="message-row assistant">
          <div className="assistant-avatar">
            <Atom size={17} />
          </div>
          <AgentProgress progress={progress} />
        </article>
      )}
      {error && (
        <Banner
          kind="error"
          message={error}
          onDismiss={onDismissError}
          className="mt-[15px] mr-0 mb-5 ml-11"
          action={
            retryAvailable ? (
              <button
                className="retry-button"
                type="button"
                onClick={onRetry}
                disabled={isSending}
              >
                Retry
              </button>
            ) : undefined
          }
        />
      )}
      <div ref={endRef} />
    </section>
  );
}
