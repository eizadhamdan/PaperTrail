import re

import pytest
from pydantic import ValidationError

from papertrail.tools import cypher_tool, vector_tool


def test_graph_search_uses_fixed_parameterized_read_query(monkeypatch) -> None:
    calls = []

    def fake_run(query, parameters):
        calls.append((query, parameters))
        return [{"paper_id": "W1"}]

    monkeypatch.setattr(cypher_tool, "run_cypher_query", fake_run)

    result = cypher_tool.search_papers(
        cypher_tool.GraphSearchInput(terms=[" Graph ", "AI"], limit=12)
    )

    query, parameters = calls[0]
    assert result == [{"paper_id": "W1"}]
    assert parameters == {
        "searches": [
            {"term": "graph", "query": "graph OR graph*"},
            {"term": "ai", "query": "ai"},
        ],
        "per_term": 100,
        "limit": 12,
    }
    assert "$searches" in query
    assert "$limit" in query
    assert not re.search(r"\b(CREATE|MERGE|DELETE|SET)\b", query, re.IGNORECASE)


def test_graph_search_rejects_empty_terms_and_oversized_limits() -> None:
    with pytest.raises(ValidationError):
        cypher_tool.GraphSearchInput(terms=[])
    with pytest.raises(ValidationError):
        cypher_tool.GraphSearchInput(terms=["graph"], limit=31)
    with pytest.raises(ValueError):
        cypher_tool.search_papers(cypher_tool.GraphSearchInput(terms=[" "]))


def test_graph_detail_tools_validate_and_parameterize_inputs(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        cypher_tool,
        "run_cypher_query",
        lambda query, parameters: calls.append((query, parameters)) or [],
    )

    assert cypher_tool.get_paper_details(" W1 ") is None
    assert cypher_tool.get_author_papers(" Ada Lovelace ", limit=2) == []
    assert calls[0][1] == {"paper_id": "W1"}
    assert calls[1][1] == {"name": "ada lovelace", "limit": 2}
    with pytest.raises(ValueError):
        cypher_tool.get_paper_details(" ")
    with pytest.raises(ValueError):
        cypher_tool.get_author_papers("Ada", limit=31)


def test_expand_papers_deduplicates_and_caps_ids(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        cypher_tool,
        "run_cypher_query",
        lambda query, parameters: calls.append((query, parameters)) or [],
    )

    assert cypher_tool.expand_papers(["W1", "W1", " W2 "]) == []
    assert calls[0][1] == {"paper_ids": ["W1", "W2"]}
    with pytest.raises(ValueError):
        cypher_tool.expand_papers([f"W{index}" for index in range(31)])


def test_vector_search_normalizes_results_and_enforces_bounds(monkeypatch) -> None:
    monkeypatch.setattr(
        vector_tool,
        "query_vector_store",
        lambda _query, n_results: [
            {"paper_id": " W1 ", "document": None, "metadata": None},
            {"paper_id": "W1", "document": "duplicate", "metadata": {}},
            {"paper_id": None, "document": "invalid", "metadata": {}},
        ][:n_results],
    )

    assert vector_tool.search_papers("  graph papers  ") == [
        {"paper_id": "W1", "document": "", "metadata": {}}
    ]
    with pytest.raises(ValueError):
        vector_tool.search_papers(" ")
    with pytest.raises(ValueError):
        vector_tool.search_papers("graph", n_results=31)


def test_document_lookup_deduplicates_and_limits_ids(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        vector_tool,
        "fetch_documents_by_ids",
        lambda paper_ids: calls.append(paper_ids) or {},
    )

    assert vector_tool.get_documents_by_ids(["W1", " W1 "]) == {}
    assert calls == [["W1"]]
    with pytest.raises(ValueError):
        vector_tool.get_documents_by_ids([f"W{index}" for index in range(51)])
