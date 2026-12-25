import logging
import threading
from types import SimpleNamespace

import pytest
from google.genai import types

from papertrail import agent as agent_module
from papertrail.agent import (
    AgentResult,
    ClaimVerificationResponse,
    EvidenceGrade,
    GroundedClaim,
    PaperTrailAgent,
    QueryPlan,
)
from papertrail.graph_store import GraphUnavailableError
from papertrail.tools.vector_tool import VectorStoreUnavailableError
from papertrail.tools.registry import ToolResult


def test_follow_up_is_rewritten(monkeypatch):
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = None
    reply = SimpleNamespace(
        text='{"standalone_query": "What methods do the GraphSAGE authors use?"}',
        usage_metadata=None,
    )
    monkeypatch.setattr(
        agent_module, "generate_content_with_retry", lambda *args, **kwargs: reply
    )
    state = PaperTrailAgent._initial_state(
        "What methods do they use?",
        [{"role": "user", "content": "Who wrote GraphSAGE?"}],
        "test-model",
        1,
        "router",
    )
    update = agent._node_contextualize(state)
    assert "GraphSAGE" in update["active_query"]


def test_contextualize_fallback_keeps_original(monkeypatch):
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = None

    def fail(*args, **kwargs):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(agent_module, "generate_content_with_retry", fail)
    state = PaperTrailAgent._initial_state(
        "What methods do they use?",
        [{"role": "user", "content": "Who wrote GraphSAGE?"}],
        "test-model",
        1,
        "router",
    )
    update = agent._node_contextualize(state)
    assert update["active_query"] == "What methods do they use?"


def test_contextualize_resolves_ordinal_to_prior_retrieved_source(monkeypatch):
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: pytest.fail(
            "explicit source references should resolve without another model call"
        ),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()
    state = PaperTrailAgent._initial_state(
        "Okay, for the first paper give me more details about it",
        [
            {
                "role": "assistant",
                "content": "Here are the retrieved papers.",
                "retrieved_sources": [
                    {
                        "paper_id": "W123",
                        "title": "A Survey on RAG Meeting LLMs",
                    },
                    {"paper_id": "W456", "title": "A different paper"},
                ],
            }
        ],
        "test-model",
        1,
        "router",
    )

    update = agent._node_contextualize(state)

    assert update["focus_paper_id"] == "W123"
    assert update["focus_paper_title"] == "A Survey on RAG Meeting LLMs"
    assert "referenced paper ID W123" in update["active_query"]


def test_focused_paper_skips_planner_and_locks_retrieval_to_source(monkeypatch):
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: pytest.fail(
            "a resolved source should not be reclassified"
        ),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()

    plan = agent._node_query_understanding(
        {
            "user_query": "Tell me about the first paper (referenced paper ID W123)",
            "active_query": "Tell me about the first paper (referenced paper ID W123)",
            "focus_paper_id": "W123",
            "focus_paper_title": "A Survey on RAG Meeting LLMs",
            "model_name": "test-model",
            "request_id": "test",
            "llm_usage": [],
        }
    )
    fusion = agent._node_candidate_fusion(
        {
            "focus_paper_id": "W123",
            "graph_raw_results": [{"paper_id": "W456"}],
            "vector_raw_results": [{"paper_id": "W789"}],
        }
    )

    assert plan["route"] == "hybrid"
    assert plan["graph_intent"] == "paper_details"
    assert plan["graph_paper_id"] == "W123"
    assert plan["semantic_query"] == "A Survey on RAG Meeting LLMs"
    assert fusion["fused_paper_ids"] == ["W123"]


def test_focused_paper_without_abstract_is_not_used_as_evidence(monkeypatch):
    monkeypatch.setattr(agent_module, "get_documents_by_ids", lambda _ids: {})
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    state = {
        "user_query": "Tell me more about paper W123",
        "focus_paper_id": "W123",
        "fused_paper_ids": ["W123"],
        "vector_raw_results": [],
        "expanded_graph_context": {},
        "graph_raw_results": [],
        "graph_query_attempts": [],
        "retrieval_errors": [],
    }

    result = agent._node_reranker(state)

    assert result["reranked_evidence"] == []
    assert result["source_ids"] == set()


def test_focused_paper_only_reports_the_selected_source():
    class Reranker:
        def predict(self, pairs):
            assert len(pairs) == 1
            return [1.0]

    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.reranker = Reranker()
    result = agent._node_reranker(
        {
            "user_query": "Tell me more about the first paper",
            "focus_paper_id": "W123",
            "focus_paper_title": "A Survey on RAG Meeting LLMs",
            "fused_paper_ids": ["W123"],
            "vector_raw_results": [
                {
                    "paper_id": "W123",
                    "document": "RAG abstract",
                    "metadata": {"title": "A Survey on RAG Meeting LLMs"},
                },
                {
                    "paper_id": "W456",
                    "document": "Polymer abstract",
                    "metadata": {"title": "Physical Chemistry of Polymers"},
                },
            ],
            "expanded_graph_context": {},
            "graph_raw_results": [],
            "graph_query_attempts": [],
            "retrieval_errors": [],
        }
    )

    assert [item["paper_id"] for item in result["reranked_evidence"]] == ["W123"]
    assert [item["paper_id"] for item in result["retrieval"]["vector_sources"]] == [
        "W123"
    ]


def test_focused_paper_does_not_retry_with_another_source():
    state = {
        "focus_paper_id": "W123",
        "current_grade": EvidenceGrade(
            sufficient=False,
            rewritten_query="a broader search",
        ),
        "active_query": "Tell me more about W123",
        "user_query": "Tell me more about W123",
        "retry_count": 0,
        "max_retries": 1,
        "attempt_history": [{"query": "Tell me more about W123"}],
        "reranked_evidence": [{"paper_id": "W123"}],
    }

    assert PaperTrailAgent._next_after_grade(state) == "abstain"


def test_focused_paper_can_load_by_id_when_graph_expansion_is_unavailable(
    monkeypatch,
):
    monkeypatch.setattr(
        agent_module,
        "expand_papers",
        lambda _ids: (_ for _ in ()).throw(GraphUnavailableError("Neo4j offline")),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)

    result = agent._node_graph_expansion(
        {
            "route": "hybrid",
            "focus_paper_id": "W123",
            "fused_paper_ids": ["W123"],
            "vector_raw_results": [],
            "retrieval_errors": [],
            "request_id": "test",
        }
    )

    assert result["expanded_graph_context"] == {}
    assert result["retrieval_errors"][0]["tool"] == "graph_expansion"


def _route_plan(mode: str) -> dict:
    return {
        "route": mode,
        "route_reason": f"test {mode} route",
        "graph_intent": "search",
        "graph_terms": ["graph", "retrieval"],
        "graph_author": "",
        "graph_paper_id": "",
        "semantic_query": "graph retrieval",
        "graph_raw_results": [],
        "graph_query_attempts": [],
        "vector_raw_results": [],
        "retrieval_errors": [],
        "fused_paper_ids": [],
        "expanded_graph_context": {},
        "reranked_evidence": [],
        "source_ids": set(),
        "llm_usage": [],
    }


def _agent_with_route(mode: str, events: list[str]) -> PaperTrailAgent:
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    barrier = threading.Barrier(2) if mode == "hybrid" else None

    def plan(_state):
        return _route_plan(mode)

    def graph(_state):
        events.append("graph")
        if barrier:
            barrier.wait(timeout=2)
        return {
            "graph_raw_results": [{"paper_id": "W-graph"}],
            "graph_query_attempts": [{"kind": "test", "result_count": 1}],
            "retrieval_errors": [],
        }

    def semantic(_state):
        events.append("semantic")
        if barrier:
            barrier.wait(timeout=2)
        return {
            "vector_raw_results": [
                {"paper_id": "W-vector", "document": "abstract", "metadata": {}}
            ]
        }

    def rerank(state):
        return {
            "reranked_evidence": [{"paper_id": "W-evidence", "score": 0.9}],
            "source_ids": {"W-evidence"},
            "retrieval": {
                "graph_result_count": len(state.get("graph_raw_results", [])),
                "vector_hit_count": len(state.get("vector_raw_results", [])),
            },
        }

    agent._node_query_understanding = plan
    agent._node_graph_retrieval = graph
    agent._node_semantic_retrieval = semantic
    agent._node_graph_expansion = lambda _state: {"expanded_graph_context": {}}
    agent._node_reranker = rerank
    agent._node_evidence_grader = lambda _state: {
        "current_grade": EvidenceGrade(sufficient=True),
        "attempt_history": [{"attempt": 1}],
    }
    agent._node_synthesis = lambda state: {
        "result": AgentResult("answer", state["retrieval"])
    }
    agent._node_verify_claims = lambda state: {"result": state["result"]}
    agent.app = agent._build_graph()
    return agent


@pytest.mark.parametrize(
    ("mode", "expected_events"),
    [
        ("graph", ["graph"]),
        ("semantic", ["semantic"]),
        ("hybrid", ["graph", "semantic"]),
    ],
)
def test_router_invokes_only_selected_retrievers(mode, expected_events) -> None:
    events = []
    agent = _agent_with_route(mode, events)

    result = agent.app.invoke(
        {
            "user_query": "graph retrieval",
            "active_query": "graph retrieval",
            "model_name": "test-model",
            "request_id": "test",
            "retry_count": 0,
            "max_retries": 1,
            "attempt_history": [],
            "llm_usage": [],
        }
    )

    assert sorted(events) == sorted(expected_events)
    assert result["result"].answer == "answer"


def test_stream_with_evidence_emits_progress_and_result() -> None:
    agent = _agent_with_route("semantic", [])

    streamed = list(
        agent.stream_with_evidence(
            "graph retrieval", model_name="test-model"
        )
    )

    assert streamed[-1][0] == "result"
    assert streamed[-1][1].answer == "answer"
    progress = streamed[:-1]
    assert progress[0] == {
        "type": "node_start",
        "node": "intent_router",
        "attempt": 1,
    }
    assert all(event["type"] in {"node_start", "node_end"} for event in progress)
    assert any(
        event["node"] == "evidence_grader"
        and event["type"] == "node_end"
        and event["detail"]["sufficient"] is True
        for event in progress
    )


def test_semantic_route_does_not_probe_neo4j(monkeypatch) -> None:
    monkeypatch.setattr(
        agent_module,
        "check_graph_connection",
        lambda: pytest.fail("semantic route must not check Neo4j"),
    )
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: SimpleNamespace(
            text=QueryPlan(
                mode="semantic",
                reason="The question asks about abstract meaning.",
                semantic_query="retrieval augmented generation",
            ).model_dump_json()
        ),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()

    result = agent._node_query_understanding(
        {
            "user_query": "What does this abstract mean?",
            "active_query": "What does this abstract mean?",
            "model_name": "test-model",
            "request_id": "test",
            "llm_usage": [],
        }
    )

    assert result["route"] == "semantic"
    assert result["semantic_query"] == "retrieval augmented generation"
    assert result["graph_terms"] == []


def test_graph_route_adds_query_keywords_to_planner_terms(monkeypatch) -> None:
    plan = QueryPlan(
        mode="graph",
        reason="The question is about related research.",
        semantic_query="graph neural network research",
        graph_terms=["graph neural networks"],
    )
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: SimpleNamespace(text=plan.model_dump_json()),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()

    result = agent._node_query_understanding(
        {
            "user_query": "What recent papers explain graph neural networks for trials?",
            "active_query": "What recent papers explain graph neural networks for trials?",
            "model_name": "test-model",
            "request_id": "test",
            "llm_usage": [],
        }
    )

    assert result["route"] == "graph"
    assert "graph neural networks" in result["graph_terms"]
    assert {"graph", "neural", "networks", "trials"} <= set(result["graph_terms"])


def test_paper_metadata_question_uses_hybrid_even_if_planner_selects_semantic(
    monkeypatch,
) -> None:
    plan = QueryPlan(
        mode="semantic",
        reason="The planner classified this as abstract content.",
        semantic_query="graph neural network papers",
    )
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: SimpleNamespace(text=plan.model_dump_json()),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()

    result = agent._node_query_understanding(
        {
            "user_query": "What methods are used in recent papers about graph neural networks?",
            "active_query": "What methods are used in recent papers about graph neural networks?",
            "model_name": "test-model",
            "request_id": "test",
            "llm_usage": [],
        }
    )

    assert result["route"] == "hybrid"
    assert "using hybrid retrieval" in result["route_reason"]
    assert "graph" in result["graph_terms"]


@pytest.mark.parametrize("planner_paper_id", [None, "W999"])
def test_paper_details_without_query_id_falls_back_to_keyword_search(
    monkeypatch, planner_paper_id
) -> None:
    plan = QueryPlan(
        mode="semantic",
        reason="The planner selected a paper-details lookup.",
        semantic_query="graph neural networks",
        graph_intent="paper_details",
        graph_paper_id=planner_paper_id,
    )
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: SimpleNamespace(text=plan.model_dump_json()),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()
    query = "What methods are used in recent papers about graph neural networks?"

    result = agent._node_query_understanding(
        {
            "user_query": query,
            "active_query": query,
            "model_name": "test-model",
            "request_id": "test",
            "llm_usage": [],
        }
    )

    assert result["route"] == "hybrid"
    assert result["graph_intent"] == "search"
    assert result["graph_paper_id"] == ""
    assert "graph" in result["graph_terms"]
    assert "No explicit paper ID" in result["route_reason"]


def test_paper_details_uses_id_explicitly_present_in_query(monkeypatch) -> None:
    plan = QueryPlan(
        mode="graph",
        reason="The request asks for a specific paper.",
        semantic_query="paper details",
        graph_intent="paper_details",
    )
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: SimpleNamespace(text=plan.model_dump_json()),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()

    result = agent._node_query_understanding(
        {
            "user_query": "Summarize paper W12345.",
            "active_query": "Summarize paper W12345.",
            "model_name": "test-model",
            "request_id": "test",
            "llm_usage": [],
        }
    )

    assert result["graph_intent"] == "paper_details"
    assert result["graph_paper_id"] == "W12345"


def test_missing_author_name_falls_back_to_keyword_search(monkeypatch) -> None:
    plan = QueryPlan(
        mode="semantic",
        reason="The planner selected an author lookup.",
        semantic_query="recent papers",
        graph_intent="author_papers",
    )
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: SimpleNamespace(text=plan.model_dump_json()),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()
    query = "Find papers by the author in question"

    result = agent._node_query_understanding(
        {
            "user_query": query,
            "active_query": query,
            "model_name": "test-model",
            "request_id": "test",
            "llm_usage": [],
        }
    )

    assert result["route"] == "hybrid"
    assert result["graph_intent"] == "search"
    assert result["graph_terms"]


def test_ambiguous_plan_explicitly_falls_back_to_hybrid(monkeypatch) -> None:
    plan = QueryPlan(
        mode="semantic",
        reason="The request could need both relationships and abstracts.",
        ambiguous=True,
        semantic_query="graph retrieval",
        graph_terms=["graph", "retrieval"],
    )
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: SimpleNamespace(text=plan.model_dump_json()),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()

    result = agent._node_query_understanding(
        {
            "user_query": "Question",
            "active_query": "Question",
            "model_name": "test-model",
            "request_id": "test",
            "llm_usage": [],
        }
    )

    assert result["route"] == "hybrid"
    assert result["route_reason"].startswith("Ambiguous request")


def test_invalid_structured_route_falls_back_to_query_search(monkeypatch) -> None:
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: SimpleNamespace(text='{"mode":"cypher"}'),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()

    result = agent._node_query_understanding(
        {
            "user_query": "Question",
            "active_query": "Question",
            "model_name": "test-model",
            "request_id": "test",
            "llm_usage": [],
        }
    )

    assert result["route"] == "semantic"
    assert result["semantic_query"] == "Question"
    assert result["graph_intent"] == "search"


def test_retry_is_bounded_and_requires_a_new_query() -> None:
    state = {
        "current_grade": EvidenceGrade(
            sufficient=False,
            rewritten_query="a focused retrieval query",
        ),
        "active_query": "original query",
        "user_query": "original query",
        "retry_count": 0,
        "max_retries": 1,
        "attempt_history": [{"query": "original query"}],
        "reranked_evidence": [],
    }

    assert PaperTrailAgent._next_after_grade(state) == "rewrite_query"
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    update = agent._node_rewrite_query(state)
    assert update == {"active_query": "a focused retrieval query", "retry_count": 1}

    state.update(update)
    state["attempt_history"].append({"query": state["active_query"]})
    assert PaperTrailAgent._next_after_grade(state) == "abstain"


def test_model_call_budget_is_enforced() -> None:
    state = {
        "llm_usage": [{}] * agent_module.MAX_MODEL_CALLS_PER_QUERY,
    }

    with pytest.raises(agent_module.AgentBudgetExceededError, match="budget"):
        PaperTrailAgent._ensure_model_budget(state)


def test_repeated_rewrite_does_not_loop() -> None:
    state = {
        "current_grade": EvidenceGrade(
            sufficient=False,
            rewritten_query="original query",
        ),
        "active_query": "different query",
        "user_query": "original query",
        "retry_count": 0,
        "max_retries": 1,
        "attempt_history": [
            {"query": "original query"},
            {"query": "different query"},
        ],
        "reranked_evidence": [{"paper_id": "W1"}],
    }

    assert PaperTrailAgent._next_after_grade(state) == "synthesis"


def test_node_traces_record_shape_and_timing_without_prompt_text(caplog) -> None:
    prompt = "private query text"

    def node(_state):
        return {"vector_raw_results": [{"paper_id": "W1"}]}

    with caplog.at_level(logging.INFO, logger=agent_module.__name__):
        PaperTrailAgent._traced_node("semantic_retrieval", node)(
            {"user_query": prompt, "request_id": "trace-id"}
        )

    record = next(
        record
        for record in caplog.records
        if getattr(record, "agent_node", None) == "semantic_retrieval"
    )
    assert record.agent_request_id == "trace-id"
    assert record.agent_duration_ms >= 0
    assert record.agent_input_fields == ["request_id", "user_query"]
    assert record.agent_output_fields == ["vector_raw_results"]
    assert prompt not in record.getMessage()


def test_hybrid_route_continues_with_vector_when_graph_is_unavailable(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        agent_module,
        "search_graph_papers",
        lambda _criteria: (_ for _ in ()).throw(
            GraphUnavailableError("Neo4j is offline")
        ),
    )
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent._node_semantic_retrieval = lambda _state: {
        "vector_raw_results": [{"paper_id": "W-vector"}]
    }

    result = agent._node_hybrid_retrieval(
        {
            "route": "hybrid",
            "graph_intent": "search",
            "graph_terms": ["graph"],
            "request_id": "test",
        }
    )

    assert result["graph_raw_results"] == []
    assert result["vector_raw_results"] == [{"paper_id": "W-vector"}]
    assert result["retrieval_errors"][0]["tool"] == "graph"


def test_hybrid_route_continues_with_graph_when_vector_is_unavailable() -> None:
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent._node_graph_retrieval = lambda _state: {
        "graph_raw_results": [{"paper_id": "W-graph"}],
        "retrieval_errors": [],
    }
    agent._node_semantic_retrieval = lambda _state: (_ for _ in ()).throw(
        VectorStoreUnavailableError("Chroma is offline")
    )

    result = agent._node_hybrid_retrieval(
        {"request_id": "test", "route": "hybrid"}
    )

    assert result["graph_raw_results"] == [{"paper_id": "W-graph"}]
    assert result["vector_raw_results"] == []
    assert result["retrieval_errors"][0]["tool"] == "vector"


def test_verifier_removes_unsupported_claims(monkeypatch) -> None:
    response = ClaimVerificationResponse(
        verifications=[
            {"claim_index": 0, "status": "unsupported", "explanation": "No support."},
            {"claim_index": 1, "status": "supported", "explanation": "Supported."},
        ]
    )
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: SimpleNamespace(
            text=response.model_dump_json()
        ),
    )
    evidence = [
        {"paper_id": "W1", "title": "First", "abstract": "Abstract one."},
        {"paper_id": "W2", "title": "Second", "abstract": "Abstract two."},
    ]
    claims = [
        GroundedClaim(statement="Unsupported claim.", source_ids=["W1"]),
        GroundedClaim(statement="Supported claim.", source_ids=["W2"]),
    ]
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()
    agent.verify_claims = True

    result = agent._node_verify_claims(
        {
            "grounded_claims": claims,
            "reranked_evidence": evidence,
            "result": AgentResult("old answer", {}),
            "model_name": "test-model",
            "llm_usage": [],
        }
    )

    assert result["result"].answer.startswith("Supported claim.")
    assert result["result"].retrieval["citation_ids"] == ["W2"]
    assert [
        item["status"]
        for item in result["result"].retrieval["claim_verification"]
    ] == ["unsupported", "supported"]


def test_verifier_abstains_when_no_claim_has_cited_abstracts() -> None:
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()
    agent.verify_claims = True

    result = agent._node_verify_claims(
        {
            "grounded_claims": [
                GroundedClaim(statement="A claim.", source_ids=["W1"])
            ],
            "reranked_evidence": [{"paper_id": "W1", "title": "Paper"}],
            "result": AgentResult("old answer", {}),
            "model_name": "test-model",
            "llm_usage": [],
        }
    )

    assert result["result"].retrieval["abstained"] is True
    assert "cannot provide a grounded answer" in result["result"].answer


def _function_response(name: str | None = None, arguments: dict | None = None):
    parts = (
        [types.Part(function_call=types.FunctionCall(name=name, args=arguments or {}))]
        if name
        else [types.Part.from_text(text="Search is complete.")]
    )
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=types.Content(role="model", parts=parts))],
        usage_metadata=None,
    )


def _react_agent(monkeypatch, responses, execute=None):
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.client = object()
    agent.verify_claims = False
    scripted = list(responses)
    monkeypatch.setattr(
        agent_module,
        "generate_content_with_retry",
        lambda *_args, **_kwargs: scripted.pop(0),
    )
    if execute is not None:
        monkeypatch.setattr(agent_module, "execute_tool", execute)
    agent._node_graph_expansion = lambda _state: {"expanded_graph_context": {}}
    agent._node_reranker = lambda state: {
        "reranked_evidence": [{"paper_id": "W1", "title": "Paper", "score": 1.0}],
        "source_ids": {"W1"},
        "retrieval": {
            "agent_mode": "react",
            "tool_calls": state.get("tool_calls", []),
            "graph_result_count": len(state.get("graph_raw_results", [])),
            "vector_hit_count": len(state.get("vector_raw_results", [])),
            "reranked_papers": [{"paper_id": "W1", "title": "Paper", "score": 1.0}],
        },
    }
    agent._node_evidence_grader = lambda state: {
        "current_grade": EvidenceGrade(sufficient=True),
        "attempt_history": [{"attempt": 1}],
        "llm_usage": state.get("llm_usage", []),
    }

    def synthesis(state):
        retrieval = dict(state["retrieval"])
        retrieval["llm_usage"] = state.get("llm_usage", [])
        return {"result": AgentResult("answer", retrieval)}

    agent._node_synthesis = synthesis
    agent._node_verify_claims = lambda state: {"result": state["result"]}
    agent.app = agent._build_graph()
    return agent


def _invoke_react(agent):
    return agent.app.invoke(
        agent._initial_state(
            "Find papers about retrieval",
            None,
            "gemini-3.8-flash",
            0,
            "react",
        )
    )


def test_react_happy_path_search_details_finish(monkeypatch) -> None:
    calls = [
        _function_response(
            "search_abstracts", {"query": "retrieval methods", "n_results": 5}
        ),
        _function_response("get_paper_details", {"paper_id": "W1"}),
        _function_response("finish_search", {"reason": "Found a matching paper."}),
    ]

    def execute(name, _arguments):
        if name == "search_abstracts":
            return ToolResult(
                {"papers": [{"id": "W1", "title": "Paper"}]},
                [{"paper_id": "W1", "document": "Abstract", "metadata": {}}],
                "vector",
            )
        if name == "get_paper_details":
            return ToolResult(
                {"papers": [{"id": "W1", "title": "Paper"}]},
                [{"paper_id": "W1", "title": "Paper"}],
                "graph",
            )
        return ToolResult({"finished": True}, [], "none")

    state = _invoke_react(_react_agent(monkeypatch, calls, execute))

    assert state["result"].answer == "answer"
    assert [call["tool"] for call in state["result"].retrieval["tool_calls"]] == [
        "search_abstracts",
        "get_paper_details",
        "finish_search",
    ]
    assert len(state["llm_usage"]) == 3
    assert state["graph_raw_results"][0]["paper_id"] == "W1"
    assert state["vector_raw_results"][0]["paper_id"] == "W1"


def test_react_returns_invalid_argument_to_model_then_accepts_correction(
    monkeypatch,
) -> None:
    responses = [
        _function_response("search_abstracts", {"query": "", "n_results": 5}),
        _function_response(
            "search_abstracts", {"query": "retrieval", "n_results": 5}
        ),
        _function_response("finish_search", {"reason": "Search complete."}),
    ]
    generation_contents = []

    agent = _react_agent(monkeypatch, [], None)
    from papertrail.tools import registry

    original_search = registry.vector_tool.search_papers

    def search(query, n_results):
        if not query.strip():
            return original_search(query, n_results)
        return [
            {"paper_id": "W1", "document": "abstract", "metadata": {}}
        ]

    monkeypatch.setattr(registry.vector_tool, "search_papers", search)

    def generate(_client, **kwargs):
        generation_contents.append(kwargs["contents"])
        return responses.pop(0)

    monkeypatch.setattr(agent_module, "generate_content_with_retry", generate)
    state = _invoke_react(agent)
    tool_calls = state["result"].retrieval["tool_calls"]

    assert "query must contain" in tool_calls[0]["error"]
    returned_parts = generation_contents[1][-1].parts
    assert "query must contain" in str(returned_parts[0].function_response.response)
    assert tool_calls[1]["error"] is None


def test_react_blocks_repeated_tool_arguments(monkeypatch) -> None:
    responses = [
        _function_response("search_abstracts", {"query": "same", "n_results": 3}),
        _function_response("search_abstracts", {"query": "same", "n_results": 3}),
        _function_response("finish_search", {"reason": "Done."}),
    ]
    executed = []

    def execute(name, arguments):
        executed.append((name, arguments))
        if name == "finish_search":
            return ToolResult({"finished": True}, [], "none")
        return ToolResult(
            {"papers": []},
            [{"paper_id": "W1", "document": "abstract", "metadata": {}}],
            "vector",
        )

    state = _invoke_react(_react_agent(monkeypatch, responses, execute))
    tool_calls = state["result"].retrieval["tool_calls"]

    assert len(executed) == 2
    assert "Already searched" in tool_calls[1]["error"]


def test_react_step_cap_stops_loop_and_keeps_gathered_results(monkeypatch) -> None:
    responses = [
        _function_response("search_abstracts", {"query": f"query {index}", "n_results": 3})
        for index in range(agent_module.REACT_MAX_STEPS + 1)
    ]
    executed = []

    def execute(_name, arguments):
        executed.append(arguments["query"])
        return ToolResult(
            {"papers": [{"id": f"W{len(executed)}"}]},
            [
                {
                    "paper_id": f"W{len(executed)}",
                    "document": "abstract",
                    "metadata": {},
                }
            ],
            "vector",
        )

    state = _invoke_react(_react_agent(monkeypatch, responses, execute))

    assert len(executed) == agent_module.REACT_MAX_STEPS
    assert len(state["llm_usage"]) == agent_module.REACT_MAX_STEPS
    assert len(state["vector_raw_results"]) == agent_module.REACT_MAX_STEPS


def test_react_propagates_unreachable_tool_error(monkeypatch) -> None:
    from papertrail.tools import registry

    agent = _react_agent(
        monkeypatch,
        [_function_response("search_graph", {"terms": ["retrieval"]})],
    )
    monkeypatch.setattr(
        registry.cypher_tool,
        "search_papers",
        lambda *_args: (_ for _ in ()).throw(
            GraphUnavailableError("Neo4j is offline")
        ),
    )

    with pytest.raises(GraphUnavailableError, match="Neo4j is offline"):
        _invoke_react(agent)


def test_claim_verification_can_be_disabled_by_configuration() -> None:
    agent = PaperTrailAgent.__new__(PaperTrailAgent)
    agent.verify_claims = False
    state = {
        "grounded_claims": [
            GroundedClaim(statement="A claim.", source_ids=["W1"])
        ],
        "reranked_evidence": [
            {"paper_id": "W1", "title": "Paper", "abstract": "Abstract."}
        ],
        "result": AgentResult("Existing grounded answer", {}),
        "model_name": "test-model",
        "llm_usage": [],
    }

    result = agent._node_verify_claims(state)

    assert result["result"].answer == "Existing grounded answer"
    assert result["result"].retrieval["claim_verification_enabled"] is False
    assert result["result"].retrieval["claim_verification"][0]["status"] == "skipped"
