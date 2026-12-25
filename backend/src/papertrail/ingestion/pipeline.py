from pathlib import Path

from papertrail.knowledge.collections import get_knowledge_collection
from papertrail.knowledge.repository import KnowledgeRepository
from papertrail.vector_store import get_embedding_model

from .chunking import chunk_text
from .parsers import parse_document


class IngestionPipeline:
    def __init__(self, repository: KnowledgeRepository | None = None) -> None:
        self.repository = repository or KnowledgeRepository()

    def ingest(self, document_id: str) -> None:
        document = self.repository.get_document(document_id)
        if document is None:
            raise ValueError("Document not found.")
        storage_path = document.get("storage_path")
        if not storage_path:
            raise ValueError("Document storage path is missing.")

        self.repository.update_document_status(document_id, "processing")
        try:
            sections = parse_document(
                Path(storage_path),
                document.get("mime_type"),
            )
            chunks: list[str] = []
            page_numbers: list[int | None] = []
            for section in sections:
                for chunk in chunk_text(section["text"]):
                    chunks.append(chunk)
                    page_numbers.append(section.get("page_number"))

            if not chunks:
                raise ValueError("The document contained no extractable text.")

            embeddings = get_embedding_model().encode(
                chunks,
                normalize_embeddings=True,
            ).tolist()
            collection = get_knowledge_collection()
            existing = collection.get(
                where={"document_id": document_id},
                include=[],
            )
            if existing.get("ids"):
                collection.delete(ids=existing["ids"])
            ids = [
                f"{document_id}:{chunk_index}"
                for chunk_index in range(len(chunks))
            ]
            metadatas = [
                {
                    "workspace_id": document["workspace_id"],
                    "document_id": document_id,
                    "source_type": document["source_type"],
                    "page_number": page_numbers[index]
                    if page_numbers[index] is not None
                    else 0,
                    "chunk_index": index,
                    "title": document["title"],
                }
                for index in range(len(chunks))
            ]
            collection.upsert(
                ids=ids,
                documents=chunks,
                embeddings=embeddings,
                metadatas=metadatas,
            )
            self.repository.update_document_status(
                document_id,
                "indexed",
                {
                    **document["metadata"],
                    "chunk_count": len(chunks),
                },
            )
        except Exception as error:
            self.repository.set_job_error(document_id, str(error))
            raise
