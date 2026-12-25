"""FastAPI routers for the n8n integration.

automation_router  /api/automation/*  X-API-Key protected, called by n8n
ui_router          /api/watchlist, /api/feedback  called by the React UI (no key,
                   same trust level as the existing chat endpoints)
"""

import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import backends, config, store
from .events import emit_event
from .ingest import IngestBusyError, IngestResult, PaperIn, ingest_papers
from .security import require_automation_key

logger = logging.getLogger(__name__)

automation_router = APIRouter(
    prefix="/api/automation",
    tags=["automation"],
    dependencies=[Depends(require_automation_key)],
)
ui_router = APIRouter(prefix="/api", tags=["watchlist"])


# ------------------------------------------------------------------ models


class IngestRequest(BaseModel):
    papers: list[PaperIn] = Field(min_length=1, max_length=500)
    extract_concepts: bool = True


class TopicIn(BaseModel):
    query: str = Field(min_length=3, max_length=300)
    label: str | None = Field(default=None, max_length=100)


class TopicOut(BaseModel):
    id: str
    query: str
    label: str | None = None
    active: bool
    created_at: str
    last_digest_at: str | None = None


class DigestPaper(BaseModel):
    paper_id: str
    title: str
    published: str | None = None
    abstract: str
    url: str | None = None


class DigestTopic(BaseModel):
    topic_id: str
    query: str
    label: str | None = None
    new_papers: list[DigestPaper]


class DigestResponse(BaseModel):
    topics: list[DigestTopic]
    total_new_papers: int


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    model_id: str | None = Field(default=None, max_length=100)
    agent_mode: Literal["router", "react"] | None = None


class AskResponse(BaseModel):
    answer: str
    abstained: bool = False
    retrieval: dict[str, Any] = Field(default_factory=dict)


class FeedbackIn(BaseModel):
    conversation_id: str = Field(min_length=1, max_length=64)
    message_id: int = Field(ge=1)
    rating: Literal["up", "down"]
    comment: str | None = Field(default=None, max_length=1000)


# -------------------------------------------------------------- automation


@automation_router.get("/ping")
def ping() -> dict[str, str]:
    """Cheap credential check for the n8n 'Test' button."""
    return {"status": "ok"}


@automation_router.post("/ingest", response_model=IngestResult)
async def ingest(request: IngestRequest) -> IngestResult:
    if len(request.papers) > config.ingest_max_papers():
        raise HTTPException(
            status_code=413,
            detail=f"At most {config.ingest_max_papers()} papers per request.",
        )
    try:
        result = await run_in_threadpool(
            ingest_papers, request.papers, extract_concepts=request.extract_concepts
        )
    except IngestBusyError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
            headers={"Retry-After": "30"},
        ) from error
    except Exception as error:  # noqa: BLE001
        logger.exception("Ingest failed")
        raise HTTPException(
            status_code=503,
            detail="Ingest failed; check that Neo4j and ChromaDB are reachable.",
        ) from error
    emit_event(
        "ingest.completed",
        {
            "received": result.received,
            "ingested": result.ingested,
            "skipped_existing": result.skipped_existing,
        },
    )
    return result


def _build_digest(limit_per_topic: int) -> DigestResponse:
    topics: list[DigestTopic] = []
    total = 0
    for topic in store.list_topics(active_only=True):
        hits = backends.search_vectors(
            topic["query"],
            n_results=limit_per_topic * 3,
            since_epoch=store.topic_created_epoch(topic),
        )
        seen = store.seen_ids(topic["id"], [hit["paper_id"] for hit in hits])
        fresh = [hit for hit in hits if hit["paper_id"] not in seen][:limit_per_topic]
        if not fresh:
            continue
        papers = []
        for hit in fresh:
            paper_id = hit["paper_id"]
            papers.append(
                DigestPaper(
                    paper_id=paper_id,
                    title=str(hit["metadata"].get("title") or "Untitled paper"),
                    published=hit["metadata"].get("published") or None,
                    abstract=str(hit["document"])[:1500],
                    url=(
                        f"https://openalex.org/{paper_id}"
                        if paper_id.startswith("W") and paper_id[1:].isdigit()
                        else None
                    ),
                )
            )
        topics.append(
            DigestTopic(
                topic_id=topic["id"],
                query=topic["query"],
                label=topic["label"],
                new_papers=papers,
            )
        )
        total += len(papers)
    return DigestResponse(topics=topics, total_new_papers=total)


@automation_router.get("/digest", response_model=DigestResponse)
async def digest(limit_per_topic: int = 5) -> DigestResponse:
    """Papers ingested since each topic was created that were not sent yet.

    Read-only: call POST /digest/ack afterwards so they are not sent twice.
    """
    limit = max(1, min(limit_per_topic, 10))
    try:
        return await run_in_threadpool(_build_digest, limit)
    except Exception as error:  # noqa: BLE001
        logger.exception("Digest failed")
        raise HTTPException(
            status_code=503, detail="The semantic paper index is unavailable."
        ) from error


class AckRequest(BaseModel):
    topic_id: str
    paper_ids: list[str] = Field(min_length=1, max_length=100)


@automation_router.post("/digest/ack", status_code=204)
def ack_digest(request: AckRequest) -> None:
    if store.get_topic(request.topic_id) is None:
        raise HTTPException(status_code=404, detail="Topic not found.")
    store.mark_seen(request.topic_id, request.paper_ids)


@automation_router.get("/topics", response_model=list[TopicOut])
def automation_topics() -> list[dict]:
    return store.list_topics(active_only=True)


@automation_router.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest) -> AskResponse:
    """One-shot grounded Q&A for n8n (e.g. a Slack/Telegram bot). Not saved to chat history."""
    # Imported here so the automation package never imports the agent at load time.
    from papertrail import api as api_module
    from papertrail.agent import InsufficientEvidenceError
    from papertrail.config import load_gemini_model_catalog

    catalog = load_gemini_model_catalog()
    model_id = request.model_id or catalog["default_model"]
    if model_id not in {model["id"] for model in catalog["models"]}:
        raise HTTPException(status_code=422, detail="Unknown Gemini model.")
    options = {"agent_mode": request.agent_mode} if request.agent_mode else {}
    try:
        result = await run_in_threadpool(
            lambda: api_module.get_agent().run_with_evidence(
                request.question, [], model_name=model_id, **options
            )
        )
    except InsufficientEvidenceError:
        emit_event("answer.abstained", {"question": request.question, "source": "n8n"})
        return AskResponse(
            answer="I could not find citable evidence for that question.",
            abstained=True,
        )
    except Exception as error:  # noqa: BLE001
        status, detail = api_module._error_to_http(error)
        raise HTTPException(status_code=status, detail=detail) from error
    return AskResponse(answer=result.answer, retrieval=result.retrieval)


# ---------------------------------------------------------------------- UI


@ui_router.get("/watchlist", response_model=list[TopicOut])
def list_watchlist() -> list[dict]:
    return store.list_topics()


@ui_router.post("/watchlist", response_model=TopicOut, status_code=201)
def add_watch_topic(topic: TopicIn) -> dict:
    try:
        return store.add_topic(topic.query, topic.label)
    except store.DuplicateTopicError as error:
        raise HTTPException(status_code=409, detail="Already watching this topic.") from error
    except store.TopicLimitError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@ui_router.delete("/watchlist/{topic_id}", status_code=204)
def remove_watch_topic(topic_id: str) -> None:
    if not store.delete_topic(topic_id):
        raise HTTPException(status_code=404, detail="Topic not found.")


@ui_router.post("/feedback", status_code=201)
def submit_feedback(feedback: FeedbackIn) -> dict[str, str]:
    from papertrail import chat_store

    conversation = chat_store.get_conversation(feedback.conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    message = next(
        (m for m in conversation["messages"] if m["id"] == feedback.message_id), None
    )
    if message is None or message["role"] != "assistant":
        raise HTTPException(status_code=404, detail="Assistant message not found.")
    store.add_feedback(
        feedback.conversation_id, feedback.message_id, feedback.rating, feedback.comment
    )
    if feedback.rating == "down":
        index = conversation["messages"].index(message)
        question = (
            conversation["messages"][index - 1]["content"] if index > 0 else ""
        )
        emit_event(
            "feedback.negative",
            {"question": question, "answer": message["content"], "comment": feedback.comment},
        )
    return {"status": "recorded"}
