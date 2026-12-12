"""Opt-in live evaluation for the labeled PaperTrail retrieval benchmark."""

import argparse
import hashlib
import json
import math
import statistics
import time
from pathlib import Path
from typing import Any, Callable

from papertrail.agent import (
    AgentResult,
    InsufficientEvidenceError,
    PaperTrailAgent,
)

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = BACKEND_ROOT.parent
DEFAULT_QUESTIONS = BACKEND_ROOT / "evals" / "questions.json"
RESULTS_DIR = BACKEND_ROOT / "evals" / "results"
CORPUS_PATH = REPOSITORY_ROOT / "data" / "raw_arxiv_papers.json"


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered)) - 1)
    return round(ordered[index], 2)


def evaluate_questions(
    questions: list[dict[str, Any]],
    runner: Callable[[str], AgentResult],
) -> dict[str, Any]:
    """Run a benchmark against an injected agent and compute retrieval metrics."""
    records = []
    latencies = []
    token_counts = []
    tool_call_counts = []
    model_call_counts = []
    answer_count = 0
    citation_valid_count = 0
    unanswerable_count = 0
    unanswerable_abstentions = 0
    answerable_count = 0
    answerable_abstentions = 0
    relevant_count = 0
    retrieved_relevant_count = 0
    reciprocal_ranks = []

    for question in questions:
        started = time.perf_counter()
        result = None
        error_type = None
        try:
            result = runner(question["question"])
        except InsufficientEvidenceError:
            error_type = "InsufficientEvidenceError"
        except Exception as error:
            error_type = type(error).__name__
        elapsed_ms = (time.perf_counter() - started) * 1000
        latencies.append(elapsed_ms)

        retrieval = result.retrieval if result else {}
        ranked_ids = [
            str(item["paper_id"])
            for item in retrieval.get("reranked_papers", [])
            if isinstance(item, dict) and item.get("paper_id") is not None
        ][:5]
        expected_ids = list(dict.fromkeys(question["expected_paper_ids"]))
        expected_set = set(expected_ids)
        positions = [ranked_ids.index(paper_id) + 1 for paper_id in expected_ids if paper_id in ranked_ids]
        relevant_count += len(expected_set)
        retrieved_relevant_count += len(set(ranked_ids) & expected_set)
        if expected_set:
            reciprocal_ranks.append(1.0 / min(positions) if positions else 0.0)

        citation_ids = retrieval.get("citation_ids", [])
        abstained = (
            error_type == "InsufficientEvidenceError"
            or bool(retrieval.get("abstained"))
            or (
                bool(result)
                and "cannot provide a grounded answer" in result.answer.casefold()
            )
        )
        if question["type"] == "unanswerable":
            unanswerable_count += 1
            unanswerable_abstentions += int(abstained)
        else:
            answerable_count += 1
            answerable_abstentions += int(abstained)

        citation_valid = None
        if result and not abstained:
            answer_count += 1
            citation_valid = bool(citation_ids) and set(citation_ids).issubset(
                set(ranked_ids)
            )
            citation_valid_count += int(citation_valid)

        usage = retrieval.get("llm_usage", [])
        tool_calls = retrieval.get("tool_calls", [])
        token_values = [
            item.get("total_tokens")
            for item in usage
            if isinstance(item, dict) and isinstance(item.get("total_tokens"), int)
        ]
        if token_values:
            token_counts.extend(token_values)
        tool_call_count = len(tool_calls) if isinstance(tool_calls, list) else 0
        model_call_count = len(usage) if isinstance(usage, list) else 0
        tool_call_counts.append(tool_call_count)
        model_call_counts.append(model_call_count)

        records.append(
            {
                "id": question["id"],
                "type": question["type"],
                "expected_paper_ids": expected_ids,
                "retrieved_paper_ids": ranked_ids,
                "retrieval_recall": (
                    len(set(ranked_ids) & expected_set) / len(expected_set)
                    if expected_set
                    else None
                ),
                "reciprocal_rank": 1.0 / min(positions) if positions else 0.0,
                "abstained": abstained,
                "citation_ids_valid": citation_valid,
                "latency_ms": round(elapsed_ms, 2),
                "tool_calls": tool_call_count,
                "model_calls": model_call_count,
                "gemini_calls": model_call_count,
                "tokens": sum(token_values),
                "error_type": error_type,
            }
        )

    by_type = {}
    for question_type in dict.fromkeys(record["type"] for record in records):
        typed_records = [
            record for record in records if record["type"] == question_type
        ]
        typed_relevant = sum(
            len(record["expected_paper_ids"]) for record in typed_records
        )
        typed_retrieved = sum(
            len(set(record["retrieved_paper_ids"]) & set(record["expected_paper_ids"]))
            for record in typed_records
        )
        typed_ranks = [
            record["reciprocal_rank"]
            for record in typed_records
            if record["expected_paper_ids"]
        ]
        by_type[question_type] = {
            "question_count": len(typed_records),
            "recall_at_5": (
                typed_retrieved / typed_relevant if typed_relevant else None
            ),
            "mrr_at_5": statistics.mean(typed_ranks) if typed_ranks else None,
            "average_tool_calls": statistics.mean(
                record["tool_calls"] for record in typed_records
            ),
            "average_model_calls": statistics.mean(
                record["model_calls"] for record in typed_records
            ),
            "latency_ms_p50": _percentile(
                [record["latency_ms"] for record in typed_records], 0.50
            ),
            "latency_ms_p95": _percentile(
                [record["latency_ms"] for record in typed_records], 0.95
            ),
            "average_tokens": statistics.mean(
                record["tokens"] for record in typed_records
            ),
        }

    summary = {
        "question_count": len(questions),
        "recall_at_5": (
            retrieved_relevant_count / relevant_count if relevant_count else None
        ),
        "mrr_at_5": statistics.mean(reciprocal_ranks) if reciprocal_ranks else None,
        "citation_id_validity_rate": (
            citation_valid_count / answer_count if answer_count else None
        ),
        "human_reviewed_claim_support_rate": None,
        "unanswerable_abstention_rate": (
            unanswerable_abstentions / unanswerable_count
            if unanswerable_count
            else None
        ),
        "answerable_abstention_rate": (
            answerable_abstentions / answerable_count if answerable_count else None
        ),
        "latency_ms_p50": _percentile(latencies, 0.50),
        "latency_ms_p95": _percentile(latencies, 0.95),
        "gemini_calls_per_query": (
            statistics.mean(model_call_counts) if model_call_counts else None
        ),
        "average_tool_calls": (
            statistics.mean(tool_call_counts) if tool_call_counts else None
        ),
        "average_model_calls": (
            statistics.mean(model_call_counts) if model_call_counts else None
        ),
        "average_reported_tokens_per_query": (
            statistics.mean(record["tokens"] for record in records)
            if records
            else None
        ),
        "total_reported_tokens": sum(token_counts),
        "failed_query_count": sum(record["error_type"] is not None for record in records),
        "by_type": by_type,
    }
    return {"summary": summary, "results": records}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Explicitly allow calls to Gemini and the configured local databases.",
    )
    parser.add_argument(
        "--questions",
        type=Path,
        default=DEFAULT_QUESTIONS,
        help="Benchmark JSON path.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Result JSON path; defaults to evals/results/<mode>.json.",
    )
    parser.add_argument(
        "--mode",
        choices=("router", "react"),
        default="router",
        help="Retrieval policy to evaluate.",
    )
    args = parser.parse_args()
    if not args.live:
        parser.error("Live services are opt-in. Pass --live to run this benchmark.")

    benchmark = json.loads(args.questions.read_text(encoding="utf-8"))
    questions = benchmark.get("questions")
    if not isinstance(questions, list) or not questions:
        parser.error("The benchmark must contain a non-empty questions array.")
    if any(not isinstance(item, dict) for item in questions):
        parser.error("Each benchmark question must be a JSON object.")
    question_ids = [item.get("id") for item in questions]
    if len(set(question_ids)) != len(question_ids):
        parser.error("Benchmark question IDs must be unique.")

    agent = PaperTrailAgent()
    report = evaluate_questions(
        questions,
        lambda question: agent.run_with_evidence(
            question, agent_mode=args.mode
        ),
    )
    corpus_digest = (
        hashlib.sha256(CORPUS_PATH.read_bytes()).hexdigest()
        if CORPUS_PATH.is_file()
        else None
    )
    output = {
        "benchmark_version": benchmark.get("version"),
        "corpus": benchmark.get("corpus"),
        "corpus_sha256": corpus_digest,
        "agent_mode": args.mode,
        **report,
    }
    output_path = args.output or RESULTS_DIR / f"{args.mode}.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(output, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )
    summary = report["summary"]
    print(
        "questions={question_count} recall@5={recall_at_5} MRR@5={mrr_at_5} "
        "citation-valid={citation_id_validity_rate} abstention(unanswerable)="
        "{unanswerable_abstention_rate} p50_ms={latency_ms_p50} p95_ms="
        "{latency_ms_p95} gemini_calls/query={gemini_calls_per_query}".format(
            **summary
        )
    )
    print(f"Report written to {output_path}")


if __name__ == "__main__":
    main()
