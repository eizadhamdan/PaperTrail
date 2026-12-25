"""Typed, parameterized read tools for the PaperTrail knowledge graph."""

import re
from typing import Annotated

from pydantic import BaseModel, Field

from papertrail.graph_store import run_cypher_query

MAX_GRAPH_RESULTS = 30

SEARCH_PAPERS_QUERY = """
UNWIND $searches AS s
CALL db.index.fulltext.queryNodes('paper_search', s.query, {limit: $per_term})
YIELD node, score
WITH s, score,
     CASE WHEN node:Paper THEN [node]
          ELSE ([(node)-[:AUTHORED]->(a:Paper) | a] +
                [(node)<-[:USES_METHOD|IN_CATEGORY]-(b:Paper) | b])[0..200]
     END AS papers
UNWIND papers AS p
WITH p, collect(DISTINCT s.term) AS matched_terms, max(score) AS score
ORDER BY size(matched_terms) DESC, score DESC, p.id
LIMIT $limit
OPTIONAL MATCH (a:Author)-[:AUTHORED]->(p)
OPTIONAL MATCH (p)-[:USES_METHOD]->(m:Concept)
OPTIONAL MATCH (p)-[:IN_CATEGORY]->(c:Category)
WITH p, matched_terms, score,
     collect(DISTINCT a.name) AS authors,
     collect(DISTINCT m.name) AS concepts,
     collect(DISTINCT c.name) AS categories
RETURN p.id AS paper_id, p.title AS title, authors, concepts, categories, matched_terms
ORDER BY size(matched_terms) DESC, score DESC, paper_id
"""

PAPER_DETAILS_QUERY = """
MATCH (p:Paper {id: $paper_id})
OPTIONAL MATCH (a:Author)-[:AUTHORED]->(p)
OPTIONAL MATCH (p)-[:USES_METHOD]->(m:Concept)
OPTIONAL MATCH (p)-[:IN_CATEGORY]->(c:Category)
RETURN p.id AS paper_id, p.title AS title,
       collect(DISTINCT a.name) AS authors,
       collect(DISTINCT m.name) AS concepts,
       collect(DISTINCT c.name) AS categories
LIMIT 1
"""

AUTHOR_PAPERS_QUERY = """
MATCH (a:Author)-[:AUTHORED]->(p:Paper)
WHERE toLower(a.name) CONTAINS $name
RETURN p.id AS paper_id, p.title AS title, a.name AS author
ORDER BY p.title, p.id
LIMIT $limit
"""

EXPAND_PAPERS_QUERY = """
MATCH (p:Paper)
WHERE p.id IN $paper_ids
OPTIONAL MATCH (a:Author)-[:AUTHORED]->(p)
OPTIONAL MATCH (p)-[:USES_METHOD]->(m:Concept)
OPTIONAL MATCH (p)-[:IN_CATEGORY]->(c:Category)
RETURN p.id AS paper_id, p.title AS title,
       collect(DISTINCT a.name) AS authors,
       collect(DISTINCT m.name) AS concepts,
       collect(DISTINCT c.name) AS categories
"""


class GraphSearchInput(BaseModel):
    terms: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        min_length=1, max_length=10
    )
    limit: int = Field(default=MAX_GRAPH_RESULTS, ge=1, le=MAX_GRAPH_RESULTS)


def _lucene_query(term: str) -> str | None:
    words = re.findall(r"\w+", term.lower())
    if not words:
        return None
    if len(words) > 1:
        return '"' + " ".join(words) + '"'
    word = words[0]
    return f"{word} OR {word}*" if len(word) >= 4 else word


def search_papers(criteria: GraphSearchInput) -> list[dict]:
    """Search papers by title, author, concept, or category using fixed Cypher."""
    normalized_terms = [
        term.strip().lower()
        for term in criteria.terms
        if term.strip()
    ]
    if not normalized_terms:
        raise ValueError("At least one non-empty graph search term is required.")
    searches = [
        {"term": term, "query": query}
        for term in normalized_terms[:10]
        if (query := _lucene_query(term))
    ]
    if not searches:
        return []
    return run_cypher_query(
        SEARCH_PAPERS_QUERY,
        {"searches": searches, "per_term": 100, "limit": criteria.limit},
    )


def get_paper_details(paper_id: str) -> dict | None:
    """Return one paper and its graph metadata, or None when its ID is unknown."""
    normalized_id = paper_id.strip()
    if not normalized_id or len(normalized_id) > 128:
        raise ValueError("paper_id must contain 1 to 128 characters.")
    records = run_cypher_query(PAPER_DETAILS_QUERY, {"paper_id": normalized_id})
    return records[0] if records else None


def get_author_papers(name: str, limit: int = MAX_GRAPH_RESULTS) -> list[dict]:
    """Return papers by an author, bounded to at most 30 results."""
    normalized_name = name.strip().lower()
    if not normalized_name or len(normalized_name) > 200:
        raise ValueError("name must contain 1 to 200 characters.")
    if not 1 <= limit <= MAX_GRAPH_RESULTS:
        raise ValueError(f"limit must be between 1 and {MAX_GRAPH_RESULTS}.")
    return run_cypher_query(
        AUTHOR_PAPERS_QUERY,
        {"name": normalized_name, "limit": limit},
    )


def expand_papers(paper_ids: list[str]) -> list[dict]:
    """Fetch graph metadata for at most 30 candidate papers."""
    normalized_ids = list(
        dict.fromkeys(str(paper_id).strip() for paper_id in paper_ids if str(paper_id).strip())
    )
    if len(normalized_ids) > MAX_GRAPH_RESULTS:
        raise ValueError(f"At most {MAX_GRAPH_RESULTS} paper IDs may be expanded.")
    if any(len(paper_id) > 128 for paper_id in normalized_ids):
        raise ValueError("Each paper ID must contain at most 128 characters.")
    if not normalized_ids:
        return []
    return run_cypher_query(EXPAND_PAPERS_QUERY, {"paper_ids": normalized_ids})
