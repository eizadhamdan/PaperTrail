import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


BACKEND_ROOT = Path(__file__).resolve().parents[3]
DATABASE_PATH = Path(
    os.getenv("KNOWLEDGE_DB", BACKEND_ROOT / "data" / "knowledge.sqlite3")
).expanduser()
if not DATABASE_PATH.is_absolute():
    DATABASE_PATH = BACKEND_ROOT / DATABASE_PATH


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


class KnowledgeRepository:
    def initialize(self) -> None:
        with _connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS workspaces (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    file_name TEXT,
                    mime_type TEXT,
                    original_url TEXT,
                    storage_path TEXT,
                    status TEXT NOT NULL DEFAULT 'queued',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS ingestion_jobs (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );
                """
            )

    def ensure_default_workspaces(self) -> list[dict]:
        defaults = [
            ("research", "Research", "Academic papers, authors and literature"),
            ("documents", "Documents", "PDFs, presentations, notes and reports"),
            ("development", "Development", "Code documentation and technical notes"),
            ("data", "Data Analysis", "CSV, Excel and analytical datasets"),
        ]
        with _connect() as connection:
            for workspace_id, name, description in defaults:
                now = _now()
                connection.execute(
                    """
                    INSERT OR IGNORE INTO workspaces
                    (id, name, description, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (workspace_id, name, description, now, now),
                )
        return self.list_workspaces()

    def list_workspaces(self) -> list[dict]:
        with _connect() as connection:
            rows = connection.execute(
                "SELECT * FROM workspaces ORDER BY created_at, name"
            ).fetchall()
        return [dict(row) for row in rows]

    def create_workspace(self, name: str, description: str | None = None) -> dict:
        now = _now()
        workspace = {
            "id": str(uuid.uuid4()),
            "name": name.strip(),
            "description": description,
            "created_at": now,
            "updated_at": now,
        }
        with _connect() as connection:
            connection.execute(
                """
                INSERT INTO workspaces (id, name, description, created_at, updated_at)
                VALUES (:id, :name, :description, :created_at, :updated_at)
                """,
                workspace,
            )
        return workspace

    def create_document(
        self,
        *,
        workspace_id: str,
        source_type: str,
        title: str,
        file_name: str | None,
        mime_type: str | None,
        storage_path: str,
    ) -> dict:
        now = _now()
        document_id = str(uuid.uuid4())
        job_id = str(uuid.uuid4())
        with _connect() as connection:
            if connection.execute(
                "SELECT 1 FROM workspaces WHERE id = ?", (workspace_id,)
            ).fetchone() is None:
                raise KeyError(workspace_id)
            connection.execute(
                """
                INSERT INTO documents (
                    id, workspace_id, source_type, title, file_name, mime_type,
                    storage_path, status, metadata_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', '{}', ?, ?)
                """,
                (
                    document_id,
                    workspace_id,
                    source_type,
                    title,
                    file_name,
                    mime_type,
                    storage_path,
                    now,
                    now,
                ),
            )
            connection.execute(
                """
                INSERT INTO ingestion_jobs
                (id, document_id, status, progress, created_at, updated_at)
                VALUES (?, ?, 'queued', 0, ?, ?)
                """,
                (job_id, document_id, now, now),
            )
        return self.get_document(document_id) | {"job_id": job_id}

    def get_document(self, document_id: str) -> dict | None:
        with _connect() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
        if row is None:
            return None
        document = dict(row)
        document["metadata"] = json.loads(document.pop("metadata_json") or "{}")
        return document

    def list_documents(self, workspace_id: str | None = None) -> list[dict]:
        with _connect() as connection:
            if workspace_id:
                rows = connection.execute(
                    "SELECT * FROM documents WHERE workspace_id = ? ORDER BY created_at DESC",
                    (workspace_id,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM documents ORDER BY created_at DESC"
                ).fetchall()
        documents = []
        for row in rows:
            document = dict(row)
            document["metadata"] = json.loads(document.pop("metadata_json") or "{}")
            documents.append(document)
        return documents

    def update_document_status(
        self,
        document_id: str,
        status: str,
        metadata: dict | None = None,
    ) -> None:
        now = _now()
        with _connect() as connection:
            if metadata is not None:
                connection.execute(
                    """
                    UPDATE documents
                    SET status = ?, metadata_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (status, json.dumps(metadata), now, document_id),
                )
            else:
                connection.execute(
                    "UPDATE documents SET status = ?, updated_at = ? WHERE id = ?",
                    (status, now, document_id),
                )
            connection.execute(
                """
                UPDATE ingestion_jobs
                SET status = ?, progress = ?, updated_at = ?
                WHERE document_id = ?
                """,
                (
                    status,
                    100 if status == "indexed" else 50 if status == "processing" else 0,
                    now,
                    document_id,
                ),
            )

    def set_job_error(self, document_id: str, error: str) -> None:
        now = _now()
        with _connect() as connection:
            connection.execute(
                """
                UPDATE documents SET status = 'failed', updated_at = ? WHERE id = ?
                """,
                (now, document_id),
            )
            connection.execute(
                """
                UPDATE ingestion_jobs
                SET status = 'failed', error = ?, updated_at = ?
                WHERE document_id = ?
                """,
                (error[:4000], now, document_id),
            )

    def get_job(self, job_id: str) -> dict | None:
        with _connect() as connection:
            row = connection.execute(
                """
                SELECT j.*, d.title, d.status AS document_status
                FROM ingestion_jobs j
                JOIN documents d ON d.id = j.document_id
                WHERE j.id = ?
                """,
                (job_id,),
            ).fetchone()
        return dict(row) if row else None

    def delete_document(self, document_id: str) -> bool:
        document = self.get_document(document_id)
        if document is None:
            return False
        storage_path = document.get("storage_path")
        if storage_path:
            path = Path(storage_path)
            if path.is_file():
                path.unlink()
        with _connect() as connection:
            connection.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        try:
            collection = __import__(
                "papertrail.knowledge.collections",
                fromlist=["get_knowledge_collection"],
            ).get_knowledge_collection()
            matches = collection.get(
                where={"document_id": document_id},
                include=[],
            )
            if matches.get("ids"):
                collection.delete(ids=matches["ids"])
        except Exception:
            pass
        return True
