import { Atom } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Message } from "../../hooks/types";
import { RetrievalEvidence } from "../evidence/RetrievalEvidence";

type MessageBubbleProps = {
  message: Message;
  answerRef?: (node: HTMLElement | null) => void;
};

export function MessageBubble({ message, answerRef }: MessageBubbleProps) {
  const isAssistant = message.role === "assistant";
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
      </div>
      {!isAssistant && <div className="user-avatar">Y</div>}
    </article>
  );
}
