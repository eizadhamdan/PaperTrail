"""Incremental, idempotent paper ingestion (what n8n calls on a schedule).

Order of writes matters:

1. Graph first (Neo4j MERGE is idempotent).
2. Vectors last. A paper "exists" once it is in ChromaDB, so if step 1 or 2 fails
   half-way, the next run sees the paper as new and repeats the idempotent work
   instead of skipping a paper that is missing from the graph.
"""

import logging
import threading
from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel, Field, field_validator

from . import backends, config

logger = logging.getLogger(__name__)

# One ingest at a time: two overlapping n8n runs would only duplicate Gemini calls.
INGEST_LOCK = threading.Lock()


class IngestBusyError(RuntimeError):
    pass


class PaperIn(BaseModel):
    """Same fields as the project's raw paper JSON (see arxiv_fetcher.py)."""

    id: str = Field(pattern=r"^[A-Za-z0-9._:-]{1,64}$")
    title: str = Field(min_length=1, max_length=1000)
    authors: list[str] = Field(default_factory=list, max_length=200)
    categories: list[str] = Field(default_factory=list, max_length=60)
    summary: str = Field(min_length=1, max_length=20_000)
    published: str | None = Field(default=None, max_length=32)

    @field_validator("title", "summary")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("authors", "categories")
    @classmethod
    def _clean_names(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for value in values:
            name = " ".join(str(value).split())[:200]
            if name and name not in cleaned:
                cleaned.append(name)
        return cleaned


class IngestResult(BaseModel):
    received: int
    duplicates_in_request: int = 0
    skipped_existing: int = 0
    ingested: int = 0
    concepts_extracted: int = 0
    concept_failures: int = 0
    ingested_ids: list[str] = Field(default_factory=list)


@dataclass
class IngestDeps:
    """The side-effecting pieces, injectable so tests need no databases or Gemini."""

    existing_ids: Callable[[list[str]], set[str]]
    embed: Callable[[list[str]], list[list[float]]]
    upsert_graph: Callable[[list[dict]], None]
    upsert_vectors: Callable[[list[dict], list[list[float]]], None]
    extract_concepts: Callable[[str, str], list[str]]


def default_deps() -> IngestDeps:
    return IngestDeps(
        existing_ids=backends.existing_paper_ids,
        embed=backends.embed_texts,
        upsert_graph=backends.upsert_graph,
        upsert_vectors=backends.upsert_vectors,
        extract_concepts=backends.extract_concepts,
    )


def ingest_papers(
    papers: list[PaperIn],
    *,
    extract_concepts: bool = True,
    deps: IngestDeps | None = None,
    max_llm: int | None = None,
) -> IngestResult:
    deps = deps or default_deps()
    limit = config.ingest_max_llm() if max_llm is None else max_llm

    if not INGEST_LOCK.acquire(blocking=False):
        raise IngestBusyError("Another ingest is already running.")
    try:
        unique: dict[str, PaperIn] = {}
        for paper in papers:
            unique.setdefault(paper.id, paper)
        result = IngestResult(
            received=len(papers), duplicates_in_request=len(papers) - len(unique)
        )

        existing = deps.existing_ids(list(unique))
        new_papers = [paper for paper in unique.values() if paper.id not in existing]
        result.skipped_existing = len(unique) - len(new_papers)
        if not new_papers:
            return result

        graph_records: list[dict] = []
        llm_budget = limit if extract_concepts else 0
        for paper in new_papers:
            concepts = list(paper.categories)  # baseline, as graph_extractor.py does
            if llm_budget > 0:
                llm_budget -= 1
                try:
                    for name in deps.extract_concepts(paper.title, paper.summary):
                        if name not in concepts:
                            concepts.append(name)
                    result.concepts_extracted += 1
                except Exception as error:  # noqa: BLE001 - one bad paper must not stop the batch
                    result.concept_failures += 1
                    logger.warning(
                        "Concept extraction failed for %s: %s", paper.id, error
                    )
            graph_records.append(
                {
                    "paper_id": paper.id,
                    "title": paper.title,
                    "authors": paper.authors,
                    "categories": paper.categories,
                    "concepts": concepts,
                }
            )

        deps.upsert_graph(graph_records)

        vector_records = [paper.model_dump() for paper in new_papers]
        embeddings = deps.embed([paper.summary for paper in new_papers])
        deps.upsert_vectors(vector_records, embeddings)

        result.ingested = len(new_papers)
        result.ingested_ids = [paper.id for paper in new_papers][:200]
        logger.info(
            "Ingested %d papers (%d skipped, %d concept calls)",
            result.ingested,
            result.skipped_existing,
            result.concepts_extracted,
        )
        return result
    finally:
        INGEST_LOCK.release()
