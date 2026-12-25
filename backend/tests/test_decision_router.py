import pytest

from papertrail.agent import PaperTrailAgent
from papertrail.decisions import router


def test_classify_intent_uses_selected_model_and_returns_probabilities(
    monkeypatch,
) -> None:
    captured = {}

    class DecisionClient:
        def decide(self, *, payload, questions):
            return {
                "task_type": {
                    "choice": "literature_research",
                    "confidence": 0.9,
                    "probabilities": {
                        "literature_research": 0.9,
                        "general_qa": 0.1,
                    },
                },
                "needs_current_web": {"noul": 0.8, "confidence": 0.9},
                "needs_workspace_sources": {"noul": 0.2, "confidence": 0.9},
                "needs_calculation": {"noul": 0.1, "confidence": 0.9},
                "complexity": {"score": 0.4},
            }

    def get_client(model):
        captured["model"] = model
        return DecisionClient()

    monkeypatch.setattr(router, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(router, "GEMINI_DECISIONS_ENABLED", True)
    monkeypatch.setattr(router, "GEMINI_DECISION_ROUTING_ENABLED", True)
    monkeypatch.setattr(router, "get_decision_client", get_client)

    result = router.classify_intent(
        "Find relevant papers",
        decision_model="gemini-decision-1",
    )

    assert captured["model"] == "gemini-decision-1"
    assert result["decision_model"] == "gemini-decision-1"
    assert result["decision_model_used"] is True
    assert result["decision_status"] == "used"
    assert result["decision_probabilities"]["task_type"] == {
        "literature_research": 0.9,
        "general_qa": 0.1,
    }


def test_classify_intent_traces_heuristic_fallback(monkeypatch) -> None:
    monkeypatch.setattr(router, "GEMINI_API_KEY", None)
    monkeypatch.setattr(router, "GEMINI_DECISIONS_ENABLED", True)
    monkeypatch.setattr(router, "GEMINI_DECISION_ROUTING_ENABLED", True)

    result = router.classify_intent(
        "Find relevant papers",
        decision_model="gemini-decision-1",
    )

    assert result["decision_model"] == "gemini-decision-1"
    assert result["decision_model_used"] is False
    assert result["decision_status"] == "no_api_key"
    assert result["decision_probabilities"] == {}


def test_classify_intent_rejects_unsupported_decision_model() -> None:
    with pytest.raises(ValueError, match="Unsupported Gemini decision model"):
        router.classify_intent("question", decision_model="unlisted-model")


def test_manual_workflow_records_that_decision_model_was_not_used() -> None:
    agent = PaperTrailAgent.__new__(PaperTrailAgent)

    result = agent._node_intent_router(
        {
            "user_query": "Find papers",
            "workflow_mode": "research",
            "decision_model_id": "gemini-decision-1",
        }
    )

    assert result["decision_trace"]["decision_model"] == "gemini-decision-1"
    assert result["decision_trace"]["decision_model_used"] is False
    assert result["decision_trace"]["decision_status"] == "manual_mode"
