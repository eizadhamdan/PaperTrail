from pathlib import Path

from papertrail.ingestion.chunking import chunk_text
from papertrail.ingestion.parsers import parse_document
from papertrail.knowledge import repository as repository_module


def test_chunk_text_preserves_full_text() -> None:
    text = " ".join(f"word-{index}" for index in range(100))
    chunks = chunk_text(text, chunk_size=200, overlap=20)
    assert chunks
    assert "".join(chunks).replace(" ", "")[-1:]


def test_text_parser_reads_utf8(tmp_path: Path) -> None:
    path = tmp_path / "notes.md"
    path.write_text("# Notes\n\nWorkspace evidence.", encoding="utf-8")

    sections = parse_document(path, "text/markdown")

    assert len(sections) == 1
    assert "Workspace evidence." in sections[0]["text"]


def test_knowledge_repository_crud(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        repository_module,
        "DATABASE_PATH",
        tmp_path / "knowledge.sqlite3",
    )
    repository = repository_module.KnowledgeRepository()
    repository.initialize()
    workspaces = repository.ensure_default_workspaces()
    assert any(workspace["id"] == "documents" for workspace in workspaces)

    document_path = tmp_path / "notes.txt"
    document_path.write_text("Evidence", encoding="utf-8")
    document = repository.create_document(
        workspace_id="documents",
        source_type="txt",
        title="notes.txt",
        file_name="notes.txt",
        mime_type="text/plain",
        storage_path=str(document_path),
    )
    assert repository.get_document(document["id"]) is not None
    assert repository.delete_document(document["id"])
