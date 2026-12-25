import { Atom } from "lucide-react";
import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Message } from "../../hooks/types";
import { RetrievalEvidence } from "../evidence/RetrievalEvidence";
import { sendFeedback } from "../../lib/watchlist";

type MessageBubbleProps = {
  message: Message;
  answerRef?: (node: HTMLElement | null) => void;
  conversationId: string | null;
};

export function MessageBubble({
  message,
  answerRef,
  conversationId,
}: MessageBubbleProps) {
  const isAssistant = message.role === "assistant";
  const [rating, setRating] = useState<"up" | "down" | null>(null);

  async function rate(value: "up" | "down") {
    if (!conversationId || typeof message.id !== "number" || rating) return;
    setRating(value);
    try {
      await sendFeedback(conversationId, message.id, value);
    } catch {
      setRating(null);
    }
  }

  return (
    <article
      ref={answerRef}
      className={`message-row ${message.role}`}
      key={message.id}
    >
      {isAssistant && (
        <div className="assistant-avatar">
          <Atom size={17} />
        </div>
      )}
      <div className="message-content-wrap">
        <div className="message-label">{isAssistant ? "PAPERTRAIL" : "YOU"}</div>
        <div className="message-content">
          {isAssistant ? (
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {message.content}
            </ReactMarkdown>
          ) : (
            message.content
          )}
        </div>
        {isAssistant && message.retrieval && (
          <RetrievalEvidence retrieval={message.retrieval} />
        )}
        {isAssistant && typeof message.id === "number" && (
          <div className="message-feedback" aria-label="Answer feedback">
            <button
              type="button"
              className={rating === "up" ? "selected" : ""}
              aria-label="Helpful answer"
              onClick={() => void rate("up")}
              disabled={rating !== null}
            >
              👍
            </button>
            <button
              type="button"
              className={rating === "down" ? "selected" : ""}
              aria-label="Unhelpful answer"
              onClick={() => void rate("down")}
              disabled={rating !== null}
            >
              👎
            </button>
          </div>
        )}
      </div>
      {!isAssistant && <div className="user-avatar">Y</div>}
    </article>
  );
}
