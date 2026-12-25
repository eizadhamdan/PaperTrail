import json
import logging
import os
import shutil
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from .agent import (
    AgentBudgetExceededError,
    AgentResult,
    GroundingValidationError,
    InsufficientEvidenceError,
    ModelUnavailableError,
    PaperTrailAgent,
)
from . import chat_store
from .automation.router import automation_router, ui_router
from .auth import limit_chat, require_ui_credentials
from .config import ensure_app_keys, load_gemini_model_catalog
from .graph_store import GraphQueryError, GraphUnavailableError, check_graph_connection
from .tools.vector_tool import VectorStoreUnavailableError
from .knowledge.repository import KnowledgeRepository
from .ingestion.pipeline import IngestionPipeline

logger = logging.getLogger(__name__)


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ConversationSummary(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str


class VectorSource(BaseModel):
    paper_id: str
    title: str | None = None
    published: str | None = None
    excerpt: str


class GraphQueryAttempt(BaseModel):
    kind: str
    tool: str | None = None
    cypher: str | None = None
    result_count: int
    parameters: dict[str, Any] | None = None
    error: str | None = None


class AttemptTrace(BaseModel):
    attempt: int
    query: str
    route: str | None = None
    route_reason: str | None = None
    retrieved_ids: list[str] = Field(default_factory=list)
    scores: list[dict[str, Any]] = Field(default_factory=list)
    grade: dict[str, Any] = Field(default_factory=dict)
    errors: list[dict[str, str]] = Field(default_factory=list)


class ToolCallTrace(BaseModel):
    step: int
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result_count: int = 0
    duration_ms: float = 0
    error: str | None = None


class RetrievalTrace(BaseModel):
    request_id: str | None = None
    agent_mode: Literal["router", "react"] = "router"
    workflow: str | None = None
    task_type: str | None = None
    decision_trace: dict | None = None
    answer_basis: str | None = None
    sources: list[dict] = Field(default_factory=list)
    standalone_query: str | None = None
    route: str | None = None
    route_reason: str | None = None
    attempt: int = 1
    graph_queries: list[GraphQueryAttempt]
    graph_result_count: int
    graph_records: list[dict[str, Any]]
    graph_results_truncated: bool
    vector_hit_count: int
    vector_sources: list[VectorSource]
    fused_candidate_count: int = 0
    reranked_papers: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[dict[str, str]] = Field(default_factory=list)
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)
    attempts: list[AttemptTrace] = Field(default_factory=list)
    grade: dict[str, Any] | None = None
    llm_usage: list[dict[str, Any]] = Field(default_factory=list)
    claim_verification_enabled: bool = True
    citation_ids: list[str] = Field(default_factory=list)
    claim_verification: list[dict[str, Any]] = Field(default_factory=list)
    abstained: bool = False


class StoredMessage(ChatTurn):
    id: int
    created_at: str
    retrieval: RetrievalTrace | None = None


class ConversationDetail(ConversationSummary):
    messages: list[StoredMessage]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str = Field(min_length=1, max_length=64)
    model_id: str | None = Field(default=None, min_length=1, max_length=100)
    decision_model_id: Literal["gemini-decision-1", "gemini-decision-2"] | None = None
    agent_mode: Literal["router", "react"] | None = None
    mode: Literal["auto", "general", "research", "documents", "data", "web"] = "auto"
    workspace_id: str | None = Field(default=None, max_length=128)
    retry: bool = False

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be blank.")
        return value


class ChatResponse(BaseModel):
    conversation: ConversationSummary
    answer: str
    retrieval: RetrievalTrace
    user_message: StoredMessage
    assistant_message: StoredMessage


class GeminiModel(BaseModel):
    id: str
    display_name: str


class GeminiModelCatalog(BaseModel):
    default_model: str
    models: list[GeminiModel]


@dataclass
class PreparedChat:
    conversation: dict[str, Any]
    user_message: dict[str, Any]
    history: list[dict[str, str]]
    cached_response: ChatResponse | None = None


@lru_cache(maxsize=1)
def get_agent() -> PaperTrailAgent:
    return PaperTrailAgent()


@lru_cache(maxsize=1)
def get_knowledge_repository() -> KnowledgeRepository:
    return KnowledgeRepository()


@asynccontextmanager
async def lifespan(_: FastAPI):
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    if ensure_app_keys():
        logger.info("Generated missing application keys in the project .env file")
    chat_store.initialize_database()
    repository = get_knowledge_repository()
    repository.initialize()
    repository.ensure_default_workspaces()
    yield


AUTH = [Depends(require_ui_credentials)]

app = FastAPI(
    title="PaperTrail API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        os.getenv("FRONTEND_ORIGIN", "http://localhost:5173"),
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)
app.include_router(automation_router)
app.include_router(ui_router, dependencies=AUTH)


@app.get("/api/health")
def health() -> dict[str, str | bool]:
    graph_available = check_graph_connection()
    return {
        "status": "ok" if graph_available else "degraded",
        "knowledge_graph_available": graph_available,
    }


class WorkspaceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=500)


@app.get("/api/workspaces", dependencies=AUTH)
def list_workspaces() -> list[dict]:
    return get_knowledge_repository().ensure_default_workspaces()


@app.post("/api/workspaces", status_code=201, dependencies=AUTH)
def create_workspace(request: WorkspaceRequest) -> dict:
    return get_knowledge_repository().create_workspace(
        request.name,
        request.description,
    )


def _run_ingestion(document_id: str) -> None:
    try:
        IngestionPipeline(get_knowledge_repository()).ingest(document_id)
    except Exception as error:
        logger.exception("Document ingestion failed: %s", document_id)


@app.post("/api/documents", dependencies=AUTH)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    workspace_id: str = "documents",
) -> dict:
    allowed = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".txt": "text/plain",
        ".md": "text/markdown",
        ".markdown": "text/markdown",
    }
    filename = Path(file.filename or "upload").name
    suffix = Path(filename).suffix.lower()
    if suffix not in allowed:
        raise HTTPException(
            status_code=422,
            detail="Unsupported format. Upload PDF, DOCX, TXT, or Markdown files.",
        )

    document_id = str(uuid.uuid4())
    upload_dir = Path(__file__).resolve().parents[2] / "data" / "uploads" / workspace_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    storage_path = upload_dir / f"{document_id}{suffix}"
    try:
        with storage_path.open("wb") as output:
            shutil.copyfileobj(file.file, output)
    finally:
        await file.close()

    repository = get_knowledge_repository()
    try:
        document = repository.create_document(
            workspace_id=workspace_id,
            source_type=suffix.lstrip("."),
            title=filename,
            file_name=filename,
            mime_type=allowed[suffix],
            storage_path=str(storage_path),
        )
    except KeyError as error:
        storage_path.unlink(missing_ok=True)
        raise HTTPException(status_code=404, detail="Workspace not found.") from error

    background_tasks.add_task(_run_ingestion, document["id"])
    return document


@app.get("/api/documents", dependencies=AUTH)
def list_documents(workspace_id: str | None = None) -> list[dict]:
    return get_knowledge_repository().list_documents(workspace_id)


@app.get("/api/documents/{document_id}", dependencies=AUTH)
def get_document(document_id: str) -> dict:
    document = get_knowledge_repository().get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


@app.delete("/api/documents/{document_id}", status_code=204, dependencies=AUTH)
def delete_document(document_id: str) -> None:
    if not get_knowledge_repository().delete_document(document_id):
        raise HTTPException(status_code=404, detail="Document not found.")


@app.post("/api/documents/{document_id}/reindex", dependencies=AUTH)
def reindex_document(
    document_id: str,
    background_tasks: BackgroundTasks,
) -> dict:
    repository = get_knowledge_repository()
    document = repository.get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    repository.update_document_status(document_id, "queued")
    background_tasks.add_task(_run_ingestion, document_id)
    return repository.get_document(document_id) or {}


@app.get("/api/jobs/{job_id}", dependencies=AUTH)
def get_ingestion_job(job_id: str) -> dict:
    job = get_knowledge_repository().get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")
    return job


@app.get("/api/models", response_model=GeminiModelCatalog, dependencies=AUTH)
def list_gemini_models() -> dict:
    try:
        return load_gemini_model_catalog()
    except (OSError, ValueError) as error:
        logger.exception("Gemini model catalog could not be loaded")
        raise HTTPException(
            status_code=500, detail="The Gemini model catalog is invalid."
        ) from error


@app.get(
    "/api/conversations",
    response_model=list[ConversationSummary],
    dependencies=AUTH,
)
def list_conversations(response: Response) -> list[dict]:
    response.headers["Cache-Control"] = "no-store"
    return chat_store.list_conversations()


@app.post(
    "/api/conversations",
    response_model=ConversationSummary,
    status_code=201,
    dependencies=AUTH,
)
def create_conversation() -> dict:
    return chat_store.create_conversation()


@app.get(
    "/api/conversations/{conversation_id}",
    response_model=ConversationDetail,
    dependencies=AUTH,
)
def get_conversation(conversation_id: str) -> dict:
    conversation = chat_store.get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@app.delete(
    "/api/conversations/{conversation_id}",
    status_code=204,
    dependencies=AUTH,
)
def delete_conversation(conversation_id: str) -> None:
    if not chat_store.delete_conversation(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")


def _prepare_chat(request: ChatRequest) -> PreparedChat:
    if request.retry:
        stored = chat_store.retry_user_message(
            request.conversation_id, request.message
        )
        if stored is None:
            raise chat_store.ConversationNotFoundError(request.conversation_id)
        conversation, user_message, history, assistant_message = stored
        if assistant_message is not None:
            if assistant_message["retrieval"] is None:
                raise chat_store.RetryMessageNotFoundError(request.conversation_id)
            return PreparedChat(
                conversation=conversation,
                user_message=user_message,
                history=history,
                cached_response=ChatResponse(
                    conversation=conversation,
                    answer=assistant_message["content"],
                    retrieval=assistant_message["retrieval"],
                    user_message=user_message,
                    assistant_message=assistant_message,
                ),
            )
    else:
        stored = chat_store.add_user_message(
            request.conversation_id, request.message
        )
        if stored is None:
            raise chat_store.ConversationNotFoundError(request.conversation_id)
        conversation, user_message, history = stored

    return PreparedChat(
        conversation=conversation,
        user_message=user_message,
        history=history,
    )


def _finish_chat(prepared: PreparedChat, result: AgentResult) -> ChatResponse:
    assistant_message = chat_store.add_assistant_message(
        prepared.conversation["id"], result.answer, result.retrieval
    )
    return ChatResponse(
        conversation=prepared.conversation,
        answer=result.answer,
        retrieval=result.retrieval,
        user_message=prepared.user_message,
        assistant_message=assistant_message,
    )


def _run_chat(request: ChatRequest, model_id: str) -> ChatResponse:
    prepared = _prepare_chat(request)
    if prepared.cached_response is not None:
        return prepared.cached_response
    mode_option = (
        {"agent_mode": request.agent_mode} if request.agent_mode is not None else {}
    )
    workflow_option = (
        {"workflow_mode": request.mode} if request.mode != "auto" else {}
    )
    workspace_option = (
        {"workspace_id": request.workspace_id}
        if request.workspace_id is not None
        else {}
    )
    decision_model_option = (
        {"decision_model_id": request.decision_model_id}
        if request.decision_model_id is not None
        else {}
    )
    result: AgentResult = get_agent().run_with_evidence(
        request.message,
        prepared.history,
        model_name=model_id,
        **mode_option,
        **workflow_option,
        **workspace_option,
        **decision_model_option,
    )
    return _finish_chat(prepared, result)


def _format_model_unavailable_detail(error: ModelUnavailableError) -> str:
    detail = (
        "Gemini is temporarily unavailable. No answer was generated; "
        "please retry when the model service is available."
    )
    retrieval = error.retrieval if isinstance(error.retrieval, dict) else {}
    if not retrieval:
        return detail

    graph_counts: list[str] = []
    for attempt in retrieval.get("graph_queries", []):
        if not isinstance(attempt, dict):
            continue
        kind = attempt.get("kind", "graph query")
        result_count = attempt.get("result_count", 0)
        graph_counts.append(f"{kind}: {result_count} rows")

    if not graph_counts:
        fused_count = retrieval.get("fused_candidate_count")
        if fused_count is not None:
            graph_counts.append(f"RRF candidates: {fused_count} papers")
        elif retrieval.get("graph_result_count") is not None:
            graph_counts.append(
                f"graph results: {retrieval['graph_result_count']} rows"
            )

    vector_hit_count = retrieval.get("vector_hit_count")
    parts: list[str] = []
    if graph_counts:
        parts.append(", ".join(graph_counts))
    if vector_hit_count is not None:
        parts.append(f"ChromaDB: {vector_hit_count} papers")

    if parts:
        detail += f" Retrieval completed ({'; '.join(parts)})."
    return detail


def _error_to_http(error: Exception) -> tuple[int, str]:
    if isinstance(error, HTTPException):
        return error.status_code, str(error.detail)
    if isinstance(error, chat_store.ConversationNotFoundError):
        return 404, "Conversation not found."
    if isinstance(error, chat_store.RetryMessageNotFoundError):
        return 409, "The last unanswered message could not be found for retry."
    if isinstance(error, AgentBudgetExceededError):
        return (
            429,
            "This query exceeded the per-query model-call budget. "
            "Please simplify the request.",
        )
    if isinstance(error, GraphUnavailableError):
        logger.exception("Knowledge graph query failed; refusing to generate answer")
        return (
            503,
            "The knowledge graph is unavailable or could not be queried. "
            "No answer was generated. Check that Neo4j is running and reachable.",
        )
    if isinstance(error, VectorStoreUnavailableError):
        logger.exception("Semantic paper index is unavailable")
        return 503, "The semantic paper index is unavailable. No answer was generated."
    if isinstance(error, GraphQueryError):
        logger.warning(
            "Read-only graph tool query was rejected: %s",
            error.__cause__ or error,
        )
        return 422, "Neo4j rejected a graph-tool query. No answer was generated."
    if isinstance(error, ModelUnavailableError):
        logger.warning("Gemini is unavailable: %s", error.__cause__ or error)
        return 503, _format_model_unavailable_detail(error)
    if isinstance(error, InsufficientEvidenceError):
        return (
            422,
            "No citable evidence was retrieved, so no answer was generated. "
            "Try a more specific question or check the indexed data.",
        )
    if isinstance(error, GroundingValidationError):
        logger.exception("Grounded response validation failed")
        return (
            502,
            "The model did not produce a response grounded in retrieved sources. "
            "No answer was saved. Please try again.",
        )
    logger.exception("PaperTrail query failed")
    return (
        500,
        "The research query could not be completed. Check the backend logs.",
    )


def _resolve_model_id(request: ChatRequest) -> str:
    try:
        catalog = load_gemini_model_catalog()
    except (OSError, ValueError) as error:
        logger.exception("Gemini model catalog could not be loaded")
        raise HTTPException(
            status_code=500, detail="The Gemini model catalog is invalid."
        ) from error

    model_id = request.model_id or catalog["default_model"]
    if model_id not in {model["id"] for model in catalog["models"]}:
        raise HTTPException(status_code=422, detail="Unknown Gemini model.")
    return model_id


@app.post(
    "/api/chat",
    response_model=ChatResponse,
    dependencies=[*AUTH, Depends(limit_chat)],
)
async def chat(request: ChatRequest) -> ChatResponse:
    model_id = _resolve_model_id(request)
    try:
        return await run_in_threadpool(_run_chat, request, model_id)
    except Exception as error:
        status, detail = _error_to_http(error)
        raise HTTPException(status_code=status, detail=detail) from error


def _sse_event(event: str, data: Any) -> str:
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {encoded}\n\n"


def _stream_chat(
    request: ChatRequest, model_id: str, prepared: PreparedChat
):
    try:
        if prepared.cached_response is not None:
            yield _sse_event(
                "result", prepared.cached_response.model_dump(mode="json")
            )
            return

        agent = get_agent()
        mode_option = (
            {"agent_mode": request.agent_mode}
            if request.agent_mode is not None
            else {}
        )
        workflow_option = (
            {"workflow_mode": request.mode} if request.mode != "auto" else {}
        )
        workspace_option = (
            {"workspace_id": request.workspace_id}
            if request.workspace_id is not None
            else {}
        )
        decision_model_option = (
            {"decision_model_id": request.decision_model_id}
            if request.decision_model_id is not None
            else {}
        )
        for item in agent.stream_with_evidence(
            request.message,
            prepared.history,
            model_name=model_id,
            **mode_option,
            **workflow_option,
            **workspace_option,
            **decision_model_option,
        ):
            if isinstance(item, tuple) and len(item) == 2 and item[0] == "result":
                response = _finish_chat(prepared, item[1])
                yield _sse_event("result", response.model_dump(mode="json"))
                return
            else:
                event_name = (
                    "tool_call"
                    if isinstance(item, dict) and item.get("type") == "tool_call"
                    else "progress"
                )
                yield _sse_event(event_name, item)
        raise RuntimeError("The agent stream completed without a result.")
    except Exception as error:
        status, detail = _error_to_http(error)
        yield _sse_event("error", {"status": status, "detail": detail})


@app.post(
    "/api/chat/stream",
    dependencies=[*AUTH, Depends(limit_chat)],
)
async def chat_stream(request: ChatRequest) -> StreamingResponse:
    model_id = _resolve_model_id(request)
    try:
        prepared = await run_in_threadpool(_prepare_chat, request)
    except Exception as error:
        status, detail = _error_to_http(error)
        raise HTTPException(status_code=status, detail=detail) from error

    return StreamingResponse(
        _stream_chat(request, model_id, prepared),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
