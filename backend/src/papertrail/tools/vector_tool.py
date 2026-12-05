"""Validated access to semantic search and stored paper abstracts."""

from papertrail.vector_store import (
    get_documents_by_ids as fetch_documents_by_ids,
    query_vector_store,
)

MAX_VECTOR_RESULTS = 30
MAX_DOCUMENT_LOOKUP = 50
MAX_QUERY_LENGTH = 4_000


class VectorStoreUnavailableError(RuntimeError):
    """Raised when the configured semantic search collection cannot be queried."""


def search_papers(query: str, n_results: int = 15) -> list[dict]:
    """Search abstracts and return normalized paper IDs, documents, and metadata."""
    normalized_query = query.strip()
    if not normalized_query or len(normalized_query) > MAX_QUERY_LENGTH:
        raise ValueError(f"query must contain 1 to {MAX_QUERY_LENGTH} characters.")
    if not 1 <= n_results <= MAX_VECTOR_RESULTS:
        raise ValueError(f"n_results must be between 1 and {MAX_VECTOR_RESULTS}.")

    try:
        results = query_vector_store(normalized_query, n_results=n_results)
    except Exception as error:
        raise VectorStoreUnavailableError(
            "The semantic paper index is unavailable."
        ) from error
    normalized = []
    seen_ids = set()
    for result in results[:n_results]:
        if not isinstance(result, dict) or result.get("paper_id") is None:
            continue
        paper_id = str(result["paper_id"]).strip()
        if not paper_id or paper_id in seen_ids:
            continue
        seen_ids.add(paper_id)
        metadata = result.get("metadata")
        normalized.append(
            {
                "paper_id": paper_id,
                "document": str(result.get("document") or ""),
                "metadata": metadata if isinstance(metadata, dict) else {},
            }
        )
    return normalized


def get_documents_by_ids(paper_ids: list[str]) -> dict[str, dict]:
    """Load stored abstracts for a bounded, de-duplicated set of paper IDs."""
    normalized_ids = list(
        dict.fromkeys(str(paper_id).strip() for paper_id in paper_ids if str(paper_id).strip())
    )
    if len(normalized_ids) > MAX_DOCUMENT_LOOKUP:
        raise ValueError(
            f"At most {MAX_DOCUMENT_LOOKUP} paper IDs may be loaded at once."
        )
    if any(not paper_id or len(paper_id) > 128 for paper_id in normalized_ids):
        raise ValueError("Each paper ID must contain 1 to 128 characters.")
    return fetch_documents_by_ids(normalized_ids)
