# PaperTrail Backend

The backend owns data ingestion utilities, graph/vector retrieval, the Gemini-powered research agent, and the HTTP API used by the React frontend. It is a Python 3.12 package under `src/papertrail/`.

For the overall architecture and the GraphRAG concepts used here, see the [repository guide](../README.md).

## Components

- `src/papertrail/api.py`: FastAPI application. It exposes conversation CRUD, chat, and health endpoints.
- `src/papertrail/chat_store.py`: SQLite schema and persistence operations for conversations and ordered messages.
- `src/papertrail/agent.py`: Selects either structured graph/semantic/hybrid routing or a bounded Gemini ReAct retrieval loop; both reuse fusion, reranking, evidence grading, synthesis, and optional claim verification.
- `src/papertrail/graph_store.py`: Creates the Neo4j driver, imports graph triples, and executes Cypher.
- `src/papertrail/vector_store.py`: Imports precomputed embeddings to ChromaDB and performs vector retrieval. The embedding model is cached for reuse within the process.
- `src/papertrail/tools/`: Typed graph and vector retrieval contracts. Graph tools use fixed parameterized read queries and cap result sizes.
- `src/papertrail/graph_extractor.py`: Builds author, category, and method relationships from paper JSON; Gemini can enrich the concepts.
- `src/papertrail/embedding_generator.py`: Generates normalized abstract embeddings using SentenceTransformers.
- `src/papertrail/arxiv_fetcher.py`: Colab-oriented collection/preprocessing script. It currently imports Google Colab utilities and is not a local command-line fetcher.
- `src/papertrail/main.py`: Optional interactive CLI using the same agent as the HTTP API.
- `tests/`: API, retrieval-order, citation-validation, and outage tests that do not need live Gemini or database services.

## Requirements

- Python 3.12
- A Gemini API key for chat and optional Gemini-based concept extraction
- Neo4j running and populated with the expected graph schema
- A populated ChromaDB collection named `arxiv_papers`
- SQLite, included with Python, for persistent conversation history

The project root `.env` is loaded by the backend configuration. Create or update it without committing secrets:

```dotenv
GEMINI_API_KEY=your-gemini-key
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your-neo4j-password
CHROMA_PERSIST_DIR=./chroma_db
EMBEDDING_MODEL_NAME=BAAI/bge-small-en-v1.5
FRONTEND_ORIGIN=http://localhost:5173
CHAT_HISTORY_DB=./data/chat_history.sqlite3
PAPERTRAIL_VERIFY_CLAIMS=true
PAPERTRAIL_USERNAME=admin
PAPERTRAIL_PASSWORD=admin
```

The frontend signs in with `PAPERTRAIL_USERNAME` and `PAPERTRAIL_PASSWORD`; both default to `admin` if unset. Change these values in the ignored project-root `.env` and restart the API for changes to take effect. Replace the default credentials before exposing PaperTrail beyond a trusted local environment. On the first API startup, PaperTrail securely generates any missing automation API key and webhook token and saves them in `.env`; existing non-empty values are preserved. Configure n8n with the generated automation key. Gemini and database credentials must still be obtained from their respective providers.

`CHROMA_PERSIST_DIR` is relative to the backend process working directory. The default `./chroma_db` points to this folder's local persistent store. That store is generated/local state and is ignored by Git.

`CHAT_HISTORY_DB` defaults to `backend/data/chat_history.sqlite3`. Relative values are resolved from the backend package root. The database is created and migrated to the current schema when the API starts; its SQLite and WAL files are ignored by Git. This is a single-install store without user authentication, so all clients connected to the same backend share its conversations.

## Install and Run

From the repository root, open a terminal in `backend/`:

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e .
```

For the Colab-oriented paper collection script, install its optional dependency from `backend/`:

```bash
python -m pip install -e ".[colab]"
```

Start the API from `backend/`:

```bash
python -m uvicorn papertrail.api:app --reload
```

The API listens at `http://127.0.0.1:8000` by default. Useful routes:

- `GET /api/health` reports API process state and probes Neo4j. It returns `{"status":"ok","knowledge_graph_available":true}` when Neo4j is reachable, or `{"status":"degraded","knowledge_graph_available":false}` when it is not. It does not check Gemini or ChromaDB connectivity.
- `GET /api/models` returns the Gemini models configured in `src/papertrail/gemini_models.json`. Set `default_model` and add `{ "id": "gemini-model-id", "display_name": "Name shown in the UI" }` entries to make models selectable in the frontend. Reload the frontend after editing the file.
- `GET /api/conversations` lists saved conversations, newest first.
- `POST /api/conversations` creates an empty conversation.
- `GET /api/conversations/{id}` loads a conversation and its ordered messages.
- `DELETE /api/conversations/{id}` deletes the conversation and its messages.
- `POST /api/chat` accepts JSON such as `{"message":"Find papers about graph neural networks","conversation_id":"..."}` and returns the answer, retrieval trace, and stored user/assistant messages.
- `POST /api/chat/stream` accepts the same JSON and streams progress events followed by the same response JSON as a `result` event. Failures after streaming begins are delivered as `error` events; pre-stream validation errors remain ordinary HTTP errors.

Both chat endpoints also accept an optional `model_id`, which must match an entry in the model catalog, and `agent_mode` (`router` or `react`). When omitted, `PAPERTRAIL_AGENT_MODE` selects the mode and defaults to `router`. The selected model is used for planning, evidence grading, and synthesis; when enabled, it is also used for claim verification. ReAct uses a catalog flash model for its tool-selection loop when available; `PAPERTRAIL_REACT_MODEL` can select another catalog model. Router queries allow six model calls; ReAct allows ten overall, at most four tool-selection steps, three tool calls per step, and 30 seconds in the loop. Each Gemini call is retried up to three times for transient failures with exponential backoff.

The stream reports progress only; grounded answer text is withheld until synthesis and claim validation finish. If a browser disconnects, the server continues running the agent to completion.

Chat input is limited to 4,000 characters. The backend loads up to the latest 12 stored turns as synthesis context; the browser cannot supply or alter that history through the chat request.

Router mode asks Gemini for a validated structured plan that selects graph, semantic, or hybrid retrieval and a supported graph-tool intent. ReAct mode asks Gemini to choose among fixed, read-only tools (`search_abstracts`, `search_graph`, author/paper lookup, and `finish_search`). It never executes model-generated Cypher. Both modes feed the same deterministic fusion and downstream evidence workflow. Graph expansion runs when graph results are available.

After reranking, an evidence grader checks whether the retrieved papers address the question. Weak evidence may trigger one meaningfully different query; repeated queries and additional retries are stopped. If no citable evidence remains, the request returns HTTP `422`. If evidence is partial, synthesis must describe the missing facets. Every generated claim must cite retrieved paper IDs. Claim verification is enabled by default; set `PAPERTRAIL_VERIFY_CLAIMS=false` to disable it. When enabled and cited abstracts are available, a structured verifier removes unsupported or uncertain claims; if none can be verified, the saved answer is an explicit abstention. If one retriever fails during hybrid search, the agent continues with the other and records the failure; if the only selected backend is unavailable, the API returns HTTP `503`.

The saved retrieval trace includes the selected mode and route, bounded per-attempt queries, tool-call arguments/results/timing/errors, retrieved IDs and scores, evidence grades, citation IDs, claim-verification outcomes, and model/token usage when reported by Gemini. Routine backend logs record request IDs, node durations, and result counts without logging full prompts or abstracts. The frontend exposes this trace in the “Retrieval evidence” panel. Gemini service outages return a retryable HTTP `503` with retrieval counts when available.

The CLI can be run from the same `backend/` working directory:

```bash
python -m papertrail.main
```

## Data Preparation

Paper artifacts live in the repository-level `data/` directory. From `backend/`, graph triples can be imported with:

```bash
python -m papertrail.graph_store --import ../data/graph_triples.json
```

To import precomputed vectors, provide the generated Parquet artifact:

```bash
python -m papertrail.vector_store --import ../data/arxiv_vectors.parquet
```

`arxiv_vectors.parquet` may need to be generated or downloaded separately; it is not guaranteed to be present in a checkout. `graph_extractor.py` can create triples from the raw paper JSON:

```bash
python -m papertrail.graph_extractor --input ../data/raw_arxiv_papers.json --output ../data/graph_triples.json
```

Embedding generation is intended for a compute host with SentenceTransformers and may use a GPU when available. The current collection script is Colab-oriented. Artifact schemas are described in [`data/README.md`](../data/README.md).

## Tests

From `backend/`, with the project environment active:

```bash
python -m pytest tests -q
```

These tests validate API persistence, route selection and tool boundaries, bounded retry decisions, citation validation, and unavailable-service behavior without calling Gemini or connecting to Neo4j/ChromaDB.

## Retrieval Evaluation

The labeled benchmark is in `evals/questions.json`; it covers graph, semantic, mixed, and unanswerable questions, with additional graph and unanswerable cases for mode comparison. Run each live evaluation explicitly from `backend/`:

```bash
python -m evals.run_eval --live --mode router
python -m evals.run_eval --live --mode react
```

`--live` is required because the run calls Gemini and the configured local databases. By default, the reports are written to `evals/results/router.json` and `evals/results/react.json`. Each report includes aggregate and per-question-type retrieval recall@5, MRR@5, citation-ID validity, unanswerable abstention, average tool/model calls, latency percentiles, token usage when reported, per-question errors, and a hash of the raw-paper corpus. Claim entailment is reported as a separate manual-review metric and is not inferred from citation-ID validity. Review benchmark labels and facets before using scores as a release gate.

## Deployment Note

Graph tools use fixed parameterized queries executed in Neo4j read transactions, with bounded result limits. Use a least-privilege Neo4j account before exposing this service to untrusted users or a public network. Claim verification is model-assisted and can be uncertain or wrong; verify important findings against the displayed excerpts and original papers.
