import base64
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from papertrail import agent as agent_module
from papertrail import api, chat_store
from papertrail.agent import (
    AgentBudgetExceededError,
    AgentResult,
    ClaimVerificationResponse,
    EvidenceGrade,
    GroundedClaim,
    GroundedResponse,
    GroundingValidationError,
    ModelUnavailableError,
    PaperTrailAgent,
)
from papertrail.graph_store import (
    GraphQueryError,
    GraphUnavailableError,
    run_cypher_query,
)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_store, "DATABASE_PATH", tmp_path / "chat-history.sqlite3")
    with TestClient(api.app) as test_client:
        yield test_client


def test_ui_auth_requires_username_and_password(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.delenv("PAPERTRAIL_AUTH_DISABLED", raising=False)
    monkeypatch.setenv("PAPERTRAIL_USERNAME", "admin")
    monkeypatch.setenv("PAPERTRAIL_PASSWORD", "admin")
    assert client.get("/api/conversations").status_code == 401
    assert client.get(
        "/api/conversations",
        headers={"Authorization": "Basic " + base64.b64encode(b"admin:wrong").decode()},
    ).status_code == 401
    assert client.get(
        "/api/conversations",
        headers={"Authorization": "Basic " + base64.b64encode(b"admin:admin").decode()},
    ).status_code == 200


def test_health_endpoint_reports_graph_available(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr(api, "check_graph_connection", lambda: True)
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "knowledge_graph_available": True,
    }


def test_health_endpoint_reports_graph_unavailable(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr(api, "check_graph_connection", lambda: False)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "degraded",
        "knowledge_graph_available": False,
    }


def test_chat_endpoint_persists_messages_and_uses_stored_history(
    client: TestClient, monkeypatch
) -> None:
    class StubAgent:
        def __init__(self) -> None:
            self.calls = []

        def run_with_evidence(
            self,
            message: str,
            history: list[dict[str, str]],
            model_name: str,
        ) -> AgentResult:
            self.calls.append((message, history, model_name))
            return AgentResult(
                answer="- A grounded answer. [W-source]",
                retrieval={
                    "graph_queries": [
                        {
                            "kind": "Gemini-generated",
                            "cypher": "MATCH (p:Paper) RETURN p.id AS paper_id",
                            "result_count": 1,
                        }
                    ],
                    "graph_result_count": 1,
                    "graph_records": [{"paper_id": "W-graph"}],
                    "graph_results_truncated": False,
                    "vector_hit_count": 1,
                    "vector_sources": [
                        {
                            "paper_id": "W-source",
                            "title": "Source paper",
                            "published": "2025-01-01",
                            "excerpt": "Evidence from the paper.",
                        }
                    ],
                },
            )

    agent = StubAgent()
    monkeypatch.setattr(api, "get_agent", lambda: agent)
    created = client.post("/api/conversations")
    conversation_id = created.json()["id"]

    response = client.post(
        "/api/chat",
        json={
            "message": "First question",
            "conversation_id": conversation_id,
            "model_id": "gemini-3.5-flash-lite",
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["answer"] == "- A grounded answer. [W-source]"
    assert result["retrieval"]["graph_result_count"] == 1
    assert result["retrieval"]["vector_hit_count"] == 1
    assert result["conversation"]["title"] == "First question"
    assert result["user_message"]["content"] == "First question"
    assert result["assistant_message"]["content"] == "- A grounded answer. [W-source]"
    assert agent.calls == [
        ("First question", [], "gemini-3.5-flash-lite")
    ]

    follow_up = client.post(
        "/api/chat",
        json={"message": "Follow-up question", "conversation_id": conversation_id},
    )
    assert follow_up.status_code == 200
    assert agent.calls[1] == (
        "Follow-up question",
        [
            {"role": "user", "content": "First question"},
            {
                "role": "assistant",
                "content": "- A grounded answer. [W-source]",
                "retrieved_sources": [
                    {"paper_id": "W-source", "title": "Source paper"}
                ],
            },
        ],
        api.load_gemini_model_catalog()["default_model"],
    )

    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert [message["role"] for message in detail["messages"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert detail["messages"][1]["retrieval"]["graph_result_count"] == 1


def test_chat_endpoint_routes_explicit_agent_mode_and_persists_tool_trace(
    client: TestClient, monkeypatch
) -> None:
    class ReactAgent:
        def run_with_evidence(
            self, message, history, model_name, agent_mode
        ) -> AgentResult:
            assert message == "Search with ReAct"
            assert agent_mode == "react"
            return AgentResult(
                answer="Grounded answer.",
                retrieval={
                    "agent_mode": agent_mode,
                    "graph_queries": [],
                    "graph_result_count": 0,
                    "graph_records": [],
                    "graph_results_truncated": False,
                    "vector_hit_count": 0,
                    "vector_sources": [],
                    "tool_calls": [
                        {
                            "step": 1,
                            "tool": "finish_search",
                            "arguments": {"reason": "Done"},
                            "result_count": 0,
                            "duration_ms": 1.5,
                            "error": None,
                        }
                    ],
                },
            )

    monkeypatch.setattr(api, "get_agent", lambda: ReactAgent())
    conversation_id = client.post("/api/conversations").json()["id"]
    response = client.post(
        "/api/chat",
        json={
            "message": "Search with ReAct",
            "conversation_id": conversation_id,
            "agent_mode": "react",
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["retrieval"]["agent_mode"] == "react"
    assert result["retrieval"]["tool_calls"][0]["tool"] == "finish_search"


def test_stream_endpoint_passes_selected_decision_model(
    client: TestClient, monkeypatch
) -> None:
    class DecisionModelAgent:
        def stream_with_evidence(
            self, message, history, model_name, decision_model_id
        ):
            assert message == "Use decision model one"
            assert decision_model_id == "gemini-decision-1"
            yield (
                "result",
                AgentResult(
                    answer="A grounded answer.",
                    retrieval={
                        "graph_queries": [],
                        "graph_result_count": 0,
                        "graph_records": [],
                        "graph_results_truncated": False,
                        "vector_hit_count": 0,
                        "vector_sources": [],
                    },
                ),
            )

    monkeypatch.setattr(api, "get_agent", lambda: DecisionModelAgent())
    conversation_id = client.post("/api/conversations").json()["id"]

    response = client.post(
        "/api/chat/stream",
        json={
            "message": "Use decision model one",
            "conversation_id": conversation_id,
            "decision_model_id": "gemini-decision-1",
        },
    )

    assert response.status_code == 200
    assert "event: result" in response.text


def test_chat_retry_reuses_saved_user_message(client: TestClient, monkeypatch) -> None:
    class RetryAgent:
        def __init__(self) -> None:
            self.calls = []

        def run_with_evidence(
            self,
            message: str,
            history: list[dict[str, str]],
            model_name: str,
        ) -> AgentResult:
            self.calls.append((message, history, model_name))
            if len(self.calls) == 1:
                raise GraphUnavailableError("Neo4j is offline")
            return AgentResult(
                answer="A grounded answer.",
                retrieval={
                    "graph_queries": [],
                    "graph_result_count": 0,
                    "graph_records": [],
                    "graph_results_truncated": False,
                    "vector_hit_count": 0,
                    "vector_sources": [],
                },
            )

    agent = RetryAgent()
    monkeypatch.setattr(api, "get_agent", lambda: agent)
    conversation_id = client.post("/api/conversations").json()["id"]
    request = {
        "message": "Retry this question",
        "conversation_id": conversation_id,
    }

    failed = client.post("/api/chat", json=request)
    assert failed.status_code == 503

    retried = client.post("/api/chat", json={**request, "retry": True})
    assert retried.status_code == 200
    assert agent.calls[0][1] == agent.calls[1][1] == []
    assert [
        message["role"]
        for message in client.get(
            f"/api/conversations/{conversation_id}"
        ).json()["messages"]
    ] == ["user", "assistant"]

    repeated = client.post("/api/chat", json={**request, "retry": True})
    assert repeated.status_code == 200
    assert repeated.json()["assistant_message"]["content"] == "A grounded answer."
    assert len(agent.calls) == 2


def test_stream_chat_emits_progress_then_persists_result(
    client: TestClient, monkeypatch
) -> None:
    class StreamingAgent:
        def stream_with_evidence(self, *_args, **_kwargs):
            yield {"type": "node_start", "node": "evidence_grader", "attempt": 1}
            yield {
                "type": "node_end",
                "node": "evidence_grader",
                "attempt": 1,
                "duration_ms": 12,
                "detail": {"sufficient": True},
            }
            yield {
                "type": "tool_call",
                "step": 1,
                "tool": "search_graph",
                "arguments": {"terms": ["retrieval"]},
                "result_count": 2,
                "duration_ms": 12.5,
                "error": None,
            }
            yield (
                "result",
                AgentResult(
                    answer="A grounded answer.",
                    retrieval={
                        "graph_queries": [],
                        "graph_result_count": 0,
                        "graph_records": [],
                        "graph_results_truncated": False,
                        "vector_hit_count": 0,
                        "vector_sources": [],
                    },
                ),
            )

    monkeypatch.setattr(api, "get_agent", lambda: StreamingAgent())
    conversation_id = client.post("/api/conversations").json()["id"]

    response = client.post(
        "/api/chat/stream",
        json={"message": "A research question", "conversation_id": conversation_id},
    )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    events = [
        block
        for block in response.text.strip().split("\n\n")
        if block.strip()
    ]
    assert [block.splitlines()[0] for block in events] == [
        "event: progress",
        "event: progress",
        "event: tool_call",
        "event: result",
    ]
    result = json.loads(events[-1].split("data: ", 1)[1])
    assert result["answer"] == "A grounded answer."
    assert result["assistant_message"]["content"] == "A grounded answer."
    saved = client.get(f"/api/conversations/{conversation_id}").json()["messages"]
    assert [message["role"] for message in saved] == ["user", "assistant"]


def test_stream_chat_errors_and_retries_like_one_shot_chat(
    client: TestClient, monkeypatch
) -> None:
    class RetryStreamingAgent:
        def __init__(self) -> None:
            self.calls = []

        def stream_with_evidence(self, message, history, model_name):
            self.calls.append((message, history, model_name))
            yield {"type": "node_start", "node": "graph_retrieval", "attempt": 1}
            if len(self.calls) == 1:
                raise GraphUnavailableError("Neo4j is offline")
            yield (
                "result",
                AgentResult(
                    answer="Recovered answer.",
                    retrieval={
                        "graph_queries": [],
                        "graph_result_count": 0,
                        "graph_records": [],
                        "graph_results_truncated": False,
                        "vector_hit_count": 0,
                        "vector_sources": [],
                    },
                ),
            )

    agent = RetryStreamingAgent()
    monkeypatch.setattr(api, "get_agent", lambda: agent)
    conversation_id = client.post("/api/conversations").json()["id"]
    request = {
        "message": "Retry this streamed question",
        "conversation_id": conversation_id,
    }

    failed = client.post("/api/chat/stream", json=request)
    failed_events = failed.text.strip().split("\n\n")
    assert [block.splitlines()[0] for block in failed_events] == [
        "event: progress",
        "event: error",
    ]
    error = json.loads(failed_events[-1].split("data: ", 1)[1])
    assert error["status"] == 503
    assert "knowledge graph" in error["detail"].lower()

    retried = client.post(
        "/api/chat/stream", json={**request, "retry": True}
    )
    retry_events = retried.text.strip().split("\n\n")
    assert [block.splitlines()[0] for block in retry_events] == [
        "event: progress",
        "event: result",
    ]
    assert agent.calls[0][1] == agent.calls[1][1] == []
    assert agent.calls[0][2] == agent.calls[1][2]

    repeated = client.post(
        "/api/chat/stream", json={**request, "retry": True}
    )
    assert repeated.text.startswith("event: result\n")
    assert len(agent.calls) == 2
    saved = client.get(f"/api/conversations/{conversation_id}").json()["messages"]
    assert [message["role"] for message in saved] == ["user", "assistant"]


def test_stream_chat_preparation_errors_are_http_responses(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr(api, "get_agent", lambda: pytest.fail("agent must not run"))

    response = client.post(
        "/api/chat/stream",
        json={"message": "Question", "conversation_id": "missing"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversation not found."


def test_chat_retry_rejects_a_different_latest_message(client: TestClient) -> None:
    conversation_id = client.post("/api/conversations").json()["id"]
    chat_store.add_user_message(conversation_id, "A different unanswered question")
    response = client.post(
        "/api/chat",
        json={
            "message": "Not yet saved",
            "conversation_id": conversation_id,
            "retry": True,
        },
    )

    assert response.status_code == 409


def test_conversation_list_and_delete(client: TestClient) -> None:
    created = client.post("/api/conversations")
    conversation_id = created.json()["id"]
    chat_store.add_user_message(conversation_id, "A question from a previous session")
    chat_store.add_assistant_message(conversation_id, "A saved answer")

    listed = client.get("/api/conversations")
    assert [item["id"] for item in listed.json()] == [conversation_id]
    assert listed.headers["cache-control"] == "no-store"
    assert (
        len(client.get(f"/api/conversations/{conversation_id}").json()["messages"])
        == 2
    )

    deleted = client.delete(f"/api/conversations/{conversation_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/conversations/{conversation_id}").status_code == 404
    assert client.get("/api/conversations").json() == []


def test_chat_response_validation_error_is_not_reported_as_catalog_error(
    client: TestClient, monkeypatch
) -> None:
    class InvalidTraceAgent:
        def run_with_evidence(
            self,
            message: str,
            history: list[dict[str, str]],
            model_name: str,
        ) -> AgentResult:
            return AgentResult(
                answer="An answer",
                retrieval={"fused_candidate_count": 1},
            )

    monkeypatch.setattr(api, "get_agent", lambda: InvalidTraceAgent())
    conversation_id = client.post("/api/conversations").json()["id"]

    response = client.post(
        "/api/chat",
        json={"message": "Research question", "conversation_id": conversation_id},
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "The research query could not be completed. Check the backend logs."
    )


def test_chat_rejects_missing_conversation(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(api, "get_agent", lambda: pytest.fail("agent must not run"))
    response = client.post(
        "/api/chat",
        json={"message": "Question", "conversation_id": "missing"},
    )

    assert response.status_code == 404


def test_chat_refuses_answer_when_graph_is_unavailable(
    client: TestClient, monkeypatch
) -> None:
    class GraphUnavailableAgent:
        def run_with_evidence(
            self,
            message: str,
            history: list[dict[str, str]],
            model_name: str,
        ) -> AgentResult:
            raise GraphUnavailableError("Neo4j is offline")

    monkeypatch.setattr(api, "get_agent", lambda: GraphUnavailableAgent())
    conversation_id = client.post("/api/conversations").json()["id"]

    response = client.post(
        "/api/chat",
        json={"message": "Research question", "conversation_id": conversation_id},
    )

    assert response.status_code == 503
    assert "No answer was generated" in response.json()["detail"]
    saved = client.get(f"/api/conversations/{conversation_id}").json()
    assert [message["role"] for message in saved["messages"]] == ["user"]


def test_gemini_outage_reports_completed_retrieval(
    client: TestClient, monkeypatch
) -> None:
    class GeminiUnavailableAgent:
        def run_with_evidence(
            self,
            message: str,
            history: list[dict[str, str]],
            model_name: str,
        ):
            raise ModelUnavailableError(
                "Gemini is unavailable during synthesis.",
                retrieval={
                    "graph_queries": [
                        {"kind": "Gemini-generated", "result_count": 0},
                        {"kind": "keyword fallback", "result_count": 2},
                    ],
                    "vector_hit_count": 5,
                },
            )

    monkeypatch.setattr(api, "get_agent", lambda: GeminiUnavailableAgent())
    conversation_id = client.post("/api/conversations").json()["id"]
    response = client.post(
        "/api/chat",
        json={"message": "Research question", "conversation_id": conversation_id},
    )

    assert response.status_code == 503
    assert "Gemini is temporarily unavailable" in response.json()["detail"]
    assert "keyword fallback: 2 rows" in response.json()["detail"]
    assert "ChromaDB: 5 papers" in response.json()["detail"]


def test_gemini_outage_handles_partial_retrieval_payload(
    client: TestClient, monkeypatch
) -> None:
    class GeminiUnavailableAgent:
        def run_with_evidence(
            self,
            message: str,
            history: list[dict[str, str]],
            model_name: str,
        ):
            raise ModelUnavailableError(
                "Gemini is unavailable during synthesis.",
                retrieval={
                    "fused_candidate_count": 15,
                    "reranked_papers": [{"paper_id": "W-123", "score": 0.9}],
                },
            )

    monkeypatch.setattr(api, "get_agent", lambda: GeminiUnavailableAgent())
    conversation_id = client.post("/api/conversations").json()["id"]
    response = client.post(
        "/api/chat",
        json={"message": "Research question", "conversation_id": conversation_id},
    )

    assert response.status_code == 503
    assert "Retrieval completed" in response.json()["detail"]
    assert "RRF candidates: 15 papers" in response.json()["detail"]


def test_model_call_budget_exhaustion_returns_429(
    client: TestClient, monkeypatch
) -> None:
    class BudgetExceededAgent:
        def run_with_evidence(self, *_args, **_kwargs):
            raise AgentBudgetExceededError("Model-call budget exhausted.")

    monkeypatch.setattr(api, "get_agent", lambda: BudgetExceededAgent())
    conversation_id = client.post("/api/conversations").json()["id"]
    response = client.post(
        "/api/chat",
        json={"message": "Research question", "conversation_id": conversation_id},
    )

    assert response.status_code == 429
    assert "model-call budget" in response.json()["detail"]


def test_gemini_model_catalog_lists_configured_models(client: TestClient) -> None:
    response = client.get("/api/models")

    assert response.status_code == 200
    catalog = response.json()
    assert catalog["default_model"] == "gemini-3.6-flash"
    assert {model["id"] for model in catalog["models"]} == {
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
    }


def test_chat_rejects_unconfigured_model(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(api, "get_agent", lambda: pytest.fail("agent must not run"))
    conversation_id = client.post("/api/conversations").json()["id"]

    response = client.post(
        "/api/chat",
        json={
            "message": "Research question",
            "conversation_id": conversation_id,
            "model_id": "not-a-configured-model",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Unknown Gemini model."


def test_gemini_generation_retries_transient_errors() -> None:
    class TemporaryGeminiFailure(Exception):
        code = 503

    class Models:
        def __init__(self) -> None:
            self.calls = 0

        def generate_content(self, **_kwargs):
            self.calls += 1
            if self.calls == 1:
                raise TemporaryGeminiFailure("Temporarily unavailable")
            return SimpleNamespace(text="generated")

    models = Models()
    result = agent_module.generate_content_with_retry(
        SimpleNamespace(models=models),
        model="gemini-3.6-flash",
        contents="prompt",
    )

    assert result.text == "generated"
    assert models.calls == 2


def test_graph_query_failure_is_not_returned_as_result_data(monkeypatch) -> None:
    class FailedSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute_read(self, operation):
            return operation(self)

        def run(self, _query: str, _parameters: dict | None = None):
            raise OSError("Neo4j is offline")

    class FailedDriver:
        def session(self):
            return FailedSession()

        def close(self) -> None:
            pass

    monkeypatch.setattr(
        "papertrail.graph_store.get_neo4j_driver", lambda: FailedDriver()
    )

    with pytest.raises(GraphUnavailableError):
        run_cypher_query("MATCH (p:Paper) RETURN p")


def test_invalid_cypher_is_distinguished_from_connection_failure(monkeypatch) -> None:
    class SyntaxFailure(Exception):
        code = "Neo.ClientError.Statement.SyntaxError"

    class InvalidSession:
        def execute_read(self, operation):
            return operation(self)

        def run(self, _query: str, _parameters: dict | None = None):
            raise SyntaxFailure("invalid Cypher")

    class InvalidDriver:
        def session(self):
            return InvalidSession()

        def close(self) -> None:
            pass

    monkeypatch.setattr(
        "papertrail.graph_store.get_neo4j_driver", lambda: InvalidDriver()
    )

    with pytest.raises(GraphQueryError):
        run_cypher_query("INVALID CYPHER")


def test_agent_graph_route_stops_when_neo4j_is_offline(monkeypatch) -> None:
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent._node_query_understanding = lambda _state: {
        "route": "graph",
        "route_reason": "Graph-only query",
        "graph_intent": "search",
        "graph_terms": ["graph", "retrieval"],
        "graph_raw_results": [],
        "graph_query_attempts": [],
        "vector_raw_results": [],
        "retrieval_errors": [],
    }
    agent.app = agent._build_graph()
    monkeypatch.setattr(agent_module, "check_graph_connection", lambda: False)
    monkeypatch.setattr(
        agent_module,
        "search_graph_papers",
        lambda *_args, **_kwargs: pytest.fail("Neo4j is offline"),
    )

    with pytest.raises(GraphUnavailableError, match="Neo4j is unavailable"):
        agent.run("Find papers about graph retrieval")


def test_agent_runs_hybrid_retrieval_and_verifies_claims(monkeypatch) -> None:
    events = []

    class Models:
        def generate_content(self, **kwargs):
            schema = kwargs["config"]["response_schema"]
            if schema is EvidenceGrade:
                events.append("grade")
                response = EvidenceGrade(sufficient=True)
            elif schema is GroundedResponse:
                events.append("synthesis")
                response = GroundedResponse(
                    claims=[
                        GroundedClaim(
                            statement="RAG combines retrieval with generation.",
                            source_ids=["W-vector"],
                        )
                    ]
                )
            elif schema is ClaimVerificationResponse:
                events.append("verify")
                response = ClaimVerificationResponse(
                    verifications=[
                        {
                            "claim_index": 0,
                            "status": "supported",
                            "explanation": "The abstract supports the claim.",
                        }
                    ]
                )
            else:
                raise AssertionError(f"Unexpected response schema: {schema}")
            return SimpleNamespace(text=response.model_dump_json())

    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = SimpleNamespace(models=Models())
    agent.verify_claims = True
    agent.reranker = SimpleNamespace(
        predict=lambda pairs: [0.9 for _ in pairs]
    )
    agent._node_query_understanding = lambda state: {
        "route": "hybrid",
        "route_reason": "The query needs relational and abstract evidence.",
        "graph_intent": "search",
        "graph_terms": ["retrieval", "generation"],
        "graph_raw_results": [],
        "graph_query_attempts": [],
        "vector_raw_results": [],
        "retrieval_errors": [],
        "semantic_query": state["active_query"],
    }
    agent.app = agent._build_graph()

    def graph_search(_criteria):
        events.append("graph")
        return [{"paper_id": "W-graph", "title": "Graph RAG"}]

    def vector_search(_query: str, n_results: int):
        events.append("vector")
        assert n_results == 15
        return [
            {
                "paper_id": "W-vector",
                "document": "RAG combines retrieval with generation.",
                "metadata": {"title": "A RAG paper", "published": "2025"},
            }
        ]

    monkeypatch.setattr(agent_module, "search_graph_papers", graph_search)
    monkeypatch.setattr(agent_module, "search_vector_papers", vector_search)
    monkeypatch.setattr(
        agent_module,
        "expand_papers",
        lambda ids: events.append("graph_expansion") or [],
    )
    monkeypatch.setattr(
        agent_module,
        "get_documents_by_ids",
        lambda _ids: {},
    )

    result = agent.run_with_evidence("What is retrieval generation?")

    assert set(events) == {"graph", "vector", "graph_expansion", "grade", "synthesis", "verify"}
    assert result.answer == (
        "RAG combines retrieval with generation. [1]\n\n"
        "**Sources**\n\n"
        "1. A RAG paper (2025)"
    )
    assert result.retrieval["graph_result_count"] == 1
    assert result.retrieval["route"] == "hybrid"
    assert [attempt["kind"] for attempt in result.retrieval["graph_queries"]] == [
        "parameterized graph search"
    ]
    assert result.retrieval["vector_hit_count"] == 1
    assert result.retrieval["vector_sources"] == [
        {
            "paper_id": "W-vector",
            "title": "A RAG paper",
            "published": "2025",
            "excerpt": "RAG combines retrieval with generation.",
        }
    ]


def test_fallback_terms_use_only_normalized_query_keywords() -> None:
    assert agent_module._fallback_terms("What is retrieval augmented generation?") == [
        "retrieval",
        "augmented",
        "generation",
    ]


def test_agent_rejects_citations_not_in_retrieved_sources(monkeypatch) -> None:
    class Models:
        def generate_content(self, **_kwargs):
            response = GroundedResponse(
                claims=[GroundedClaim(statement="Unsupported", source_ids=["W-fake"])]
            )
            return SimpleNamespace(text=response.model_dump_json())

    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = SimpleNamespace(models=Models())

    with pytest.raises(GroundingValidationError):
        agent._node_synthesis(
            {
                "user_query": "Question",
                "model_name": "test-model",
                "conversation_history": [],
                "reranked_evidence": [
                    {"paper_id": "W-real", "title": "Paper", "abstract": "Evidence."}
                ],
                "source_ids": {"W-real"},
                "retrieval": {},
                "llm_usage": [],
                "attempt_history": [],
            }
        )


def test_chat_endpoint_rejects_blank_message(client: TestClient) -> None:
    created = client.post("/api/conversations").json()
    response = client.post(
        "/api/chat",
        json={"message": "   ", "conversation_id": created["id"]},
    )

    assert response.status_code == 422
