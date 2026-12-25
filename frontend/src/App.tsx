import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { Banner } from "./components/ui/Banner";
import { Composer } from "./components/chat/Composer";
import { MessageList } from "./components/chat/MessageList";
import { WelcomeScreen } from "./components/chat/WelcomeScreen";
import { Sidebar } from "./components/layout/Sidebar";
import { Topbar } from "./components/layout/Topbar";
import { AboutPage } from "./components/layout/AboutPage";
import { DocumentsPage } from "./components/layout/DocumentsPage";
import { useChat } from "./hooks/useChat";
import { useConversations } from "./hooks/useConversations";
import { useDecisionModel } from "./hooks/useDecisionModel";
import { useHealth } from "./hooks/useHealth";
import { useModels } from "./hooks/useModels";
import { saveCredentials } from "./lib/http";
import type { WorkflowMode } from "./lib/api";
import { PanelLeftOpen } from "lucide-react";

function App() {
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [activeView, setActiveView] = useState<"chat" | "about" | "documents">("chat");
  const [loginPromptOpen, setLoginPromptOpen] = useState(false);
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [selectedMode, setSelectedMode] = useState<WorkflowMode>("auto");
  const [selectedWorkspace, setSelectedWorkspace] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const wasSendingRef = useRef(false);
  const noticeTimerRef = useRef<number | null>(null);
  const reportError = useCallback((message: string) => {
    setError(message || null);
  }, []);
  const health = useHealth();
  const markApiUnavailable = useCallback(() => {
    health.setApiOnline(false);
  }, [health.setApiOnline]);
  const models = useModels(reportError);
  const decisionModel = useDecisionModel();
  const conversations = useConversations({
    onError: reportError,
    onApiUnavailable: markApiUnavailable,
  });
  const chat = useChat({
    activeId: conversations.activeId,
    setActiveId: conversations.setActiveId,
    selectedModel: models.selectedModel,
    selectedDecisionModel: decisionModel.selectedDecisionModel,
    selectedMode,
    selectedWorkspace,
    upsertConversation: conversations.upsertConversation,
    setApiOnline: health.setApiOnline,
    setGraphAvailable: health.setGraphAvailable,
    onError: reportError,
  });
  const isBusy = chat.isSending || conversations.isLoadingConversation;
  const activeConversation = conversations.conversations.find(
    ({ id }) => id === conversations.activeId,
  );

  useEffect(() => {
    const mediaQuery = window.matchMedia("(max-width: 760px)");
    const updateViewport = () => setIsMobile(mediaQuery.matches);
    updateViewport();
    mediaQuery.addEventListener("change", updateViewport);
    return () => mediaQuery.removeEventListener("change", updateViewport);
  }, []);

  useEffect(() => {
    const showLoginPrompt = () => setLoginPromptOpen(true);
    window.addEventListener("papertrail:unauthorized", showLoginPrompt);
    return () =>
      window.removeEventListener("papertrail:unauthorized", showLoginPrompt);
  }, []);

  useEffect(() => {
    if (!mobileNavOpen) return;
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") setMobileNavOpen(false);
    }
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [mobileNavOpen]);

  useEffect(() => {
    if (health.apiOnline && health.graphAvailable === false) {
      setError(
        "The knowledge graph is unavailable. New queries will be rejected until Neo4j is reachable.",
      );
    }
  }, [health.apiOnline, health.graphAvailable]);

  useEffect(() => {
    if (wasSendingRef.current && !chat.isSending) {
      textareaRef.current?.focus();
    }
    wasSendingRef.current = chat.isSending;
  }, [chat.isSending]);

  useEffect(
    () => () => {
      if (noticeTimerRef.current !== null) {
        window.clearTimeout(noticeTimerRef.current);
      }
    },
    [],
  );

  useEffect(() => {
    function handleNewConversationShortcut(event: KeyboardEvent) {
      if (
        !isBusy &&
        (event.ctrlKey || event.metaKey) &&
        event.key.toLowerCase() === "k"
      ) {
        event.preventDefault();
        beginConversation();
      }
    }
    window.addEventListener("keydown", handleNewConversationShortcut);
    return () =>
      window.removeEventListener("keydown", handleNewConversationShortcut);
  });

  function beginConversation() {
    if (isBusy || conversations.deletingId) return;
    if (conversations.startConversation()) {
      chat.clearChat();
      setError(null);
      setNotice(null);
      setActiveView("chat");
      setMobileNavOpen(false);
      textareaRef.current?.focus();
    }
  }

  async function openConversation(id: string) {
    if (isBusy) return;
    setActiveView("chat");
    setError(null);
    setNotice(null);
    setMobileNavOpen(false);
    await conversations.openConversation(id, chat.loadMessages);
  }

  async function deleteConversation(id: string) {
    const wasActive = conversations.activeId === id;
    const deleted = await conversations.deleteConversation(id);
    if (deleted) {
      setNotice("Conversation deleted.");
      if (noticeTimerRef.current !== null) {
        window.clearTimeout(noticeTimerRef.current);
      }
      noticeTimerRef.current = window.setTimeout(() => {
        setNotice(null);
        noticeTimerRef.current = null;
      }, 5000);
    }
    if (deleted && wasActive) {
      chat.clearChat();
      setError(null);
    }
  }

  function chooseSuggestion(suggestion: string) {
    chat.setDraft(suggestion);
    textareaRef.current?.focus();
  }

  const captureTextarea = useCallback((textarea: HTMLTextAreaElement | null) => {
    textareaRef.current = textarea;
  }, []);

  function retryMessage() {
    if (chat.failedMessage) {
      void chat.sendMessage(chat.failedMessage.content, true);
    }
  }

  function dismissFailedMessage() {
    setError(null);
    chat.dismissFailed();
  }

  function submitCredentials(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!username.trim() || !password) return;
    saveCredentials(username.trim(), password);
    setLoginPromptOpen(false);
    setPassword("");
    window.location.reload();
  }

  return (
    <div className="app-shell">
      {mobileNavOpen && (
        <button
          className="mobile-scrim"
          onClick={() => setMobileNavOpen(false)}
          aria-label="Close navigation"
          type="button"
        />
      )}
      <aside
        className={`sidebar ${mobileNavOpen ? "sidebar-open" : ""} ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}
        aria-hidden={isMobile && !mobileNavOpen}
        inert={isMobile && !mobileNavOpen}
      >
        <Sidebar
          conversations={conversations.conversations}
          activeId={conversations.activeId}
          isBusy={isBusy}
          deletingId={conversations.deletingId}
          apiOnline={health.apiOnline}
          graphAvailable={health.graphAvailable}
          onNewConversation={beginConversation}
          onOpen={(id) => void openConversation(id)}
          onDelete={(id) => void deleteConversation(id)}
          onClose={() => setMobileNavOpen(false)}
          onOpenAbout={() => {
            setActiveView("about");
            setMobileNavOpen(false);
          }}
          onOpenDocuments={() => {
            setActiveView("documents");
            setMobileNavOpen(false);
          }}
          onToggleCollapsed={() =>
            setSidebarCollapsed((collapsed) => !collapsed)
          }
          collapsed={sidebarCollapsed}
        />
      </aside>
      {sidebarCollapsed && !isMobile && (
        <button
          className="sidebar-expand"
          type="button"
          onClick={() => setSidebarCollapsed(false)}
          aria-label="Expand sidebar"
        >
          <PanelLeftOpen size={18} />
        </button>
      )}

      <main className="main-panel">
        <Topbar
          title={
            activeView === "about"
              ? "About PaperTrail"
              : activeView === "documents"
                ? "Documents"
              : activeConversation?.title ?? "New conversation"
          }
          models={models.models}
          selectedModel={models.selectedModel}
          selectedDecisionModel={decisionModel.selectedDecisionModel}
          disabled={isBusy}
          onSelectModel={models.chooseModel}
          onSelectDecisionModel={decisionModel.chooseDecisionModel}
          onOpenNavigation={() => setMobileNavOpen(true)}
        />
        {activeView === "about" ? (
          <div className="chat-scroll about-scroll">
            <AboutPage />
          </div>
        ) : activeView === "documents" ? (
          <div className="chat-scroll">
            <DocumentsPage
              selectedWorkspace={selectedWorkspace}
              onSelectWorkspace={setSelectedWorkspace}
            />
          </div>
        ) : (
          <>
        <div
          className={`chat-scroll ${chat.messages.length === 0 ? "chat-scroll-empty" : ""}`}
        >
          {chat.messages.length === 0 ? (
            <WelcomeScreen onChooseSuggestion={chooseSuggestion} />
          ) : (
            <MessageList
              messages={chat.messages}
              conversationId={conversations.activeId}
              isSending={chat.isSending}
              progress={chat.progress}
              isLoadingConversation={conversations.isLoadingConversation}
              error={error}
              retryAvailable={chat.failedMessage !== null}
              onRetry={retryMessage}
              onDismissError={dismissFailedMessage}
            />
          )}
          {chat.messages.length === 0 && conversations.isLoadingConversation && (
            <div className="loading-indicator" role="status">
              Loading conversation…
            </div>
          )}
        </div>

        <footer className="composer-area">
          {notice && (
            <Banner
              kind="notice"
              message={notice}
              onDismiss={() => setNotice(null)}
              className="mb-2.5"
            />
          )}
          {error && chat.messages.length === 0 && (
            <Banner
              kind="error"
              message={error}
              onDismiss={dismissFailedMessage}
              className="mt-0 mr-0 mb-2.5 ml-0"
              action={
                chat.failedMessage ? (
                  <button
                    className="retry-button"
                    type="button"
                    onClick={retryMessage}
                    disabled={chat.isSending}
                  >
                    Retry
                  </button>
                ) : undefined
              }
            />
          )}
          {chat.failedMessage && !error && (
            <Banner
              kind="error"
              message="Your message was not answered."
              onDismiss={dismissFailedMessage}
              className="mt-0 mr-0 mb-2.5 ml-0"
              action={
                <button
                  className="retry-button"
                  type="button"
                  onClick={retryMessage}
                  disabled={chat.isSending}
                >
                  Retry
                </button>
              }
            />
          )}
          <Composer
            value={chat.draft}
            disabled={isBusy}
            isSending={chat.isSending}
            mode={selectedMode}
            onModeChange={setSelectedMode}
            onChange={chat.setDraft}
            onSubmit={chat.submitDraft}
            onStopGenerating={chat.stopGenerating}
            onTextareaReady={captureTextarea}
          />
          <div className="disclaimer">
            PaperTrail can make mistakes. Verify important findings against the
            original papers.
          </div>
        </footer>
          </>
        )}
      </main>
      {loginPromptOpen && (
        <div className="key-modal-backdrop" role="presentation">
          <form className="key-modal" onSubmit={submitCredentials}>
            <h2>Sign in to PaperTrail</h2>
            <p>Use the username and password configured in the backend .env.</p>
            <label>
              Username
              <input
                type="text"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                autoComplete="username"
                autoFocus
              />
            </label>
            <label>
              Password
              <input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete="current-password"
              />
            </label>
            <button type="submit" disabled={!username.trim() || !password}>
              Sign in
            </button>
          </form>
        </div>
      )}
    </div>
  );
}

export default App;
