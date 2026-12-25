import { useEffect, useRef, useState } from "react";
import {
  deleteDocument,
  listDocuments,
  listWorkspaces,
  uploadDocument,
  type KnowledgeDocument,
  type Workspace,
} from "../../lib/api";

type DocumentsPageProps = {
  selectedWorkspace: string | null;
  onSelectWorkspace: (workspaceId: string) => void;
};

export function DocumentsPage({
  selectedWorkspace,
  onSelectWorkspace,
}: DocumentsPageProps) {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);

  async function refresh(workspaceId: string | null) {
    try {
      setDocuments(await listDocuments(workspaceId ?? undefined));
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load documents.");
    }
  }

  useEffect(() => {
    void (async () => {
      try {
        const loaded = await listWorkspaces();
        setWorkspaces(loaded);
        if (!selectedWorkspace) {
          const documentsWorkspace =
            loaded.find((workspace) => workspace.id === "documents") ?? loaded[0];
          if (documentsWorkspace) onSelectWorkspace(documentsWorkspace.id);
        }
        await refresh(selectedWorkspace);
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Could not load workspaces.");
      }
    })();
  }, []);

  useEffect(() => {
    void refresh(selectedWorkspace);
  }, [selectedWorkspace]);

  async function handleUpload(file: File) {
    if (!selectedWorkspace) return;
    setUploading(true);
    try {
      await uploadDocument(selectedWorkspace, file);
      await refresh(selectedWorkspace);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not upload document.");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function handleDelete(documentId: string) {
    try {
      await deleteDocument(documentId);
      await refresh(selectedWorkspace);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not delete document.");
    }
  }

  return (
    <div className="documents-page">
      <header className="documents-header">
        <div>
          <span className="documents-eyebrow">KNOWLEDGE WORKSPACE</span>
          <h1>Documents</h1>
        </div>
        <button
          className="documents-upload"
          type="button"
          disabled={uploading || !selectedWorkspace}
          onClick={() => fileRef.current?.click()}
        >
          {uploading ? "Uploading…" : "Upload document"}
        </button>
        <input
          ref={fileRef}
          className="documents-file-input"
          type="file"
          accept=".pdf,.docx,.txt,.md,.markdown"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) void handleUpload(file);
          }}
        />
      </header>

      <div className="workspace-tabs">
        {workspaces.map((workspace) => (
          <button
            type="button"
            key={workspace.id}
            className={selectedWorkspace === workspace.id ? "active" : ""}
            onClick={() => onSelectWorkspace(workspace.id)}
          >
            {workspace.name}
          </button>
        ))}
      </div>

      {error && <div className="documents-error">{error}</div>}
      <div className="document-list">
        {documents.map((document) => (
          <article className="document-card" key={document.id}>
            <div>
              <h2>{document.title}</h2>
              <p>
                {document.source_type.toUpperCase()} · {document.status}
                {typeof document.metadata.chunk_count === "number"
                  ? ` · ${document.metadata.chunk_count} chunks`
                  : ""}
              </p>
            </div>
            <button
              type="button"
              onClick={() => void handleDelete(document.id)}
              aria-label={`Delete ${document.title}`}
            >
              Delete
            </button>
          </article>
        ))}
        {documents.length === 0 && (
          <div className="documents-empty">
            No documents in this workspace yet.
          </div>
        )}
      </div>
    </div>
  );
}
