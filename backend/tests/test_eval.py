import pytest

from evals.run_eval import evaluate_questions
from papertrail.agent import AgentResult, InsufficientEvidenceError


def test_eval_metrics_report_retrieval_citations_and_abstention() -> None:
    questions = [
        {
            "id": "answerable-with-hit",
            "type": "semantic",
            "question": "first",
            "expected_paper_ids": ["A", "B"],
        },
        {
            "id": "answerable-without-hit",
            "type": "graph",
            "question": "second",
            "expected_paper_ids": ["C"],
        },
        {
            "id": "unanswerable",
            "type": "unanswerable",
            "question": "third",
            "expected_paper_ids": [],
        },
    ]

    def run(question):
        if question == "third":
            raise InsufficientEvidenceError("No evidence")
        if question == "first":
            return AgentResult(
                answer="Grounded answer",
                retrieval={
                    "reranked_papers": [{"paper_id": "X"}, {"paper_id": "B"}],
                    "citation_ids": ["B"],
                    "llm_usage": [{"total_tokens": 40}],
                    "tool_calls": [{"tool": "search_abstracts"}],
                },
            )
        return AgentResult(
            answer="Grounded answer",
            retrieval={
                "reranked_papers": [{"paper_id": "X"}],
                "citation_ids": ["X"],
                "llm_usage": [],
            },
        )

    report = evaluate_questions(questions, run)
    summary = report["summary"]

    assert summary["recall_at_5"] == pytest.approx(1 / 3)
    assert summary["mrr_at_5"] == pytest.approx(0.25)
    assert summary["citation_id_validity_rate"] == 1
    assert summary["unanswerable_abstention_rate"] == 1
    assert summary["total_reported_tokens"] == 40
    assert summary["average_tool_calls"] == pytest.approx(1 / 3)
    assert summary["average_model_calls"] == pytest.approx(1 / 3)
    assert summary["by_type"]["semantic"]["question_count"] == 1
    assert report["results"][0]["tool_calls"] == 1
    assert report["results"][2]["error_type"] == "InsufficientEvidenceError"
