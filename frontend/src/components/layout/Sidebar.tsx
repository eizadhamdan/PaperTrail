import { Atom, Info, PanelLeftClose, Plus, X } from "lucide-react";
import type { ConversationSummary } from "../../lib/api";
import { ConnectionStatus } from "../sidebar/ConnectionStatus";
import { ConversationList } from "../sidebar/ConversationList";
import { IconButton } from "../ui/IconButton";
import { Watchlist } from "../sidebar/Watchlist";

type SidebarProps = {
  conversations: ConversationSummary[];
  activeId: string | null;
  isBusy: boolean;
  deletingId: string | null;
  apiOnline: boolean | null;
  graphAvailable: boolean | null;
  onNewConversation: () => void;
  onOpen: (id: string) => void;
  onDelete: (id: string) => void;
  onClose: () => void;
  onOpenAbout: () => void;
  onOpenDocuments: () => void;
  onToggleCollapsed: () => void;
  collapsed: boolean;
};

export function Sidebar({
  conversations,
  activeId,
  isBusy,
  deletingId,
  apiOnline,
  graphAvailable,
  onNewConversation,
  onOpen,
  onDelete,
  onClose,
  onOpenAbout,
  onOpenDocuments,
  onToggleCollapsed,
  collapsed,
}: SidebarProps) {
  return (
    <>
      <div className="brand-lockup">
        <div className="brand-mark">
          <Atom size={23} strokeWidth={1.8} />
        </div>
        <div className="brand-name">PaperTrail</div>
        <IconButton
          className="mobile-close"
          onClick={onClose}
          label="Close navigation"
        >
          <X size={18} />
        </IconButton>
        {!collapsed && (
          <IconButton
            className="desktop-collapse"
            onClick={onToggleCollapsed}
            label="Collapse sidebar"
          >
            <PanelLeftClose size={18} />
          </IconButton>
        )}
      </div>
      <button
        className="new-chat-button"
        onClick={onNewConversation}
        disabled={isBusy || deletingId !== null}
        type="button"
      >
        <Plus size={20} />
        <span>New conversation</span>
        <span className="shortcut">Ctrl K</span>
      </button>
      <div className="sidebar-section-label">
        <span>CONVERSATION HISTORY</span>
      </div>
      <ConversationList
        conversations={conversations}
        activeId={activeId}
        isBusy={isBusy}
        deletingId={deletingId}
        onOpen={onOpen}
        onDelete={onDelete}
      />
      <Watchlist />
      <button
        className="about-button"
        type="button"
        onClick={onOpenDocuments}
      >
        <span>Documents</span>
      </button>
      <ConnectionStatus
        apiOnline={apiOnline}
        graphAvailable={graphAvailable}
      />
      <button className="about-button" type="button" onClick={onOpenAbout}>
        <Info size={16} />
        <span>About PaperTrail</span>
      </button>
    </>
  );
}
