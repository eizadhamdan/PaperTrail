import pytest

from papertrail.graph_store import GraphUnavailableError
from papertrail.tools import registry
from papertrail.tools.vector_tool import VectorStoreUnavailableError


def test_abstract_search_exposes_compact_preview_and_keeps_full_record(
    monkeypatch,
) -> None:
    record = {
        "paper_id": "W1",
        "document": "x" * 500,
        "metadata": {"title": "Title", "authors": ["A. Author"]},
    }
    monkeypatch.setattr(
        registry.vector_tool,
        "search_papers",
        lambda _query, n_results: [record][:n_results],
    )

    result = registry.execute_tool(
        "search_abstracts", {"query": "focused query", "n_results": 1}
    )

    assert result.records == [record]
    assert result.model_result == {
        "papers": [
            {
                "id": "W1",
                "title": "Title",
                "snippet": "x" * 300,
                "authors": ["A. Author"],
            }
        ]
    }


def test_graph_tool_argument_validation_and_outage_propagation(monkeypatch) -> None:
    with pytest.raises(ValueError):
        registry.execute_tool("search_graph", {"terms": []})

    monkeypatch.setattr(
        registry.cypher_tool,
        "search_papers",
        lambda _criteria: (_ for _ in ()).throw(
            GraphUnavailableError("Neo4j is offline")
        ),
    )
    with pytest.raises(GraphUnavailableError, match="Neo4j is offline"):
        registry.execute_tool("search_graph", {"terms": ["retrieval"]})


def test_vector_store_outage_propagates(monkeypatch) -> None:
    monkeypatch.setattr(
        registry.vector_tool,
        "search_papers",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            VectorStoreUnavailableError("Chroma is offline")
        ),
    )

    with pytest.raises(VectorStoreUnavailableError, match="Chroma is offline"):
        registry.execute_tool(
            "search_abstracts", {"query": "retrieval", "n_results": 3}
        )
