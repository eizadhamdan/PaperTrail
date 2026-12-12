import { MessageSquareText, Trash2 } from "lucide-react";
import type { ConversationSummary } from "../../lib/api";

type ConversationListProps = {
  conversations: ConversationSummary[];
  activeId: string | null;
  isBusy: boolean;
  deletingId: string | null;
  onOpen: (id: string) => void;
  onDelete: (id: string) => void;
};

export function ConversationList({
  conversations,
  activeId,
  isBusy,
  deletingId,
  onOpen,
  onDelete,
}: ConversationListProps) {
  if (conversations.length === 0) {
    return (
      <div className="conversation-list">
        <p className="empty-history">
          Your research conversations will appear here.
        </p>
      </div>
    );
  }
  return (
    <div className="conversation-list">
      {conversations.map((conversation) => (
        <div
          className={`conversation-item ${activeId === conversation.id ? "active" : ""}`}
          key={conversation.id}
        >
          <button
            className="conversation-select"
            disabled={isBusy}
            onClick={() => onOpen(conversation.id)}
          >
            <MessageSquareText size={16} />
            <span className="conversation-title">{conversation.title}</span>
          </button>
          <button
            className="conversation-delete"
            aria-label={`Delete ${conversation.title}`}
            type="button"
            disabled={isBusy || deletingId !== null}
            aria-busy={deletingId === conversation.id}
            onClick={() => onDelete(conversation.id)}
          >
            <Trash2 size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}
