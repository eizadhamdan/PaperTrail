"""Function declarations and bounded execution for retrieval-agent tools."""

from dataclasses import dataclass
from typing import Any, Literal

from google.genai import types
from pydantic import BaseModel, Field

from . import cypher_tool, vector_tool


@dataclass
class ToolResult:
    model_result: dict[str, Any]
    records: list[dict[str, Any]]
    result_kind: Literal["graph", "vector", "none"]


class FinishSearchArgs(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class SearchAbstractsArgs(BaseModel):
    query: str
    n_results: int = 15


class AuthorPapersArgs(BaseModel):
    name: str


class PaperDetailsArgs(BaseModel):
    paper_id: str


def _schema(
    properties: dict[str, types.Schema], required: list[str]
) -> types.Schema:
    return types.Schema(
        type="OBJECT",
        properties=properties,
        required=required,
    )


DECLARATIONS = [
    types.FunctionDeclaration(
        name="search_abstracts",
        description=(
            "Search paper abstracts by meaning when the question asks about methods, "
            "findings, or concepts expressed in paper text. Use a concise natural-"
            "language query and request only as many results as needed."
        ),
        parameters=_schema(
            {
                "query": types.Schema(
                    type="STRING",
                    description="A focused semantic search query, 1-4000 characters.",
                ),
                "n_results": types.Schema(
                    type="INTEGER",
                    description="Number of papers to return, from 1 to 30.",
                ),
            },
            ["query", "n_results"],
        ),
    ),
    types.FunctionDeclaration(
        name="search_graph",
        description=(
            "Search fixed graph metadata when you need papers linked by title, "
            "author, method/concept, or category. Supply 1-10 short terms; do not "
            "use this for abstract meaning or write Cypher."
        ),
        parameters=_schema(
            {
                "terms": types.Schema(
                    type="ARRAY",
                    description="One to ten short title, author, concept, or category terms.",
                    items=types.Schema(type="STRING"),
                )
            },
            ["terms"],
        ),
    ),
    types.FunctionDeclaration(
        name="get_author_papers",
        description=(
            "Find papers attributed to a particular author when the question names "
            "an author. Pass the author's name as written; do not use for broad topic search."
        ),
        parameters=_schema(
            {
                "name": types.Schema(
                    type="STRING",
                    description="An author name, 1-200 characters.",
                )
            },
            ["name"],
        ),
    ),
    types.FunctionDeclaration(
        name="get_paper_details",
        description=(
            "Fetch graph metadata for one already identified paper when the question "
            "needs its authors, concepts, or categories. Requires its exact paper ID."
        ),
        parameters=_schema(
            {
                "paper_id": types.Schema(
                    type="STRING",
                    description="The exact paper ID, 1-128 characters.",
                )
            },
            ["paper_id"],
        ),
    ),
    types.FunctionDeclaration(
        name="finish_search",
        description=(
            "Stop retrieval when enough relevant candidates have been gathered, or "
            "when the available tools cannot help further. Give a brief reason; the "
            "existing fusion, reranking, grading, and synthesis steps will continue."
        ),
        parameters=_schema(
            {
                "reason": types.Schema(
                    type="STRING",
                    description="Why retrieval is complete, 1-500 characters.",
                )
            },
            ["reason"],
        ),
    ),
]


_DECLARATION_NAMES = {declaration.name for declaration in DECLARATIONS}


def _authors(record: dict[str, Any], metadata: dict[str, Any]) -> list[str]:
    authors = record.get("authors") or metadata.get("authors") or []
    if isinstance(authors, str):
        return [authors] if authors else []
    if isinstance(authors, list):
        return [str(author) for author in authors if author]
    author = record.get("author")
    return [str(author)] if author else []


def _paper_preview(
    record: dict[str, Any], *, result_kind: Literal["graph", "vector"]
) -> dict[str, Any]:
    metadata = record.get("metadata") or {}
    if not isinstance(metadata, dict):
        metadata = {}
    paper_id = record.get("paper_id") or record.get("p.id") or record.get("id")
    title = record.get("title") or metadata.get("title") or ""
    text = record.get("document") or record.get("abstract") or ""
    if not text and result_kind == "graph":
        text = record.get("snippet") or ""
    return {
        "id": str(paper_id or ""),
        "title": str(title)[:500],
        "snippet": str(text)[:300],
        "authors": _authors(record, metadata),
    }


def execute_tool(name: str, arguments: dict[str, Any]) -> ToolResult:
    """Run a declared tool and return compact model-facing results plus full records."""
    if name not in _DECLARATION_NAMES:
        raise ValueError(f"Unknown retrieval tool: {name}")

    if name == "search_abstracts":
        validated = SearchAbstractsArgs.model_validate(arguments)
        records = vector_tool.search_papers(
            validated.query,
            n_results=validated.n_results,
        )
        return ToolResult(
            {"papers": [_paper_preview(row, result_kind="vector") for row in records]},
            records,
            "vector",
        )

    if name == "search_graph":
        criteria = cypher_tool.GraphSearchInput(terms=arguments.get("terms", []))
        records = cypher_tool.search_papers(criteria)
        return ToolResult(
            {"papers": [_paper_preview(row, result_kind="graph") for row in records]},
            records,
            "graph",
        )

    if name == "get_author_papers":
        validated = AuthorPapersArgs.model_validate(arguments)
        records = cypher_tool.get_author_papers(validated.name)
        return ToolResult(
            {"papers": [_paper_preview(row, result_kind="graph") for row in records]},
            records,
            "graph",
        )

    if name == "get_paper_details":
        validated = PaperDetailsArgs.model_validate(arguments)
        record = cypher_tool.get_paper_details(validated.paper_id)
        records = [record] if record else []
        return ToolResult(
            {"papers": [_paper_preview(row, result_kind="graph") for row in records]},
            records,
            "graph",
        )

    finish = FinishSearchArgs.model_validate(arguments)
    return ToolResult(
        {"finished": True, "reason": finish.reason},
        [],
        "none",
    )
