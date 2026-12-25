# PaperTrail Backend

The backend is a Python 3.12 FastAPI service under `src/papertrail/`. It provides the LangGraph research agent, document ingestion, SQLite persistence, Neo4j/ChromaDB retrieval, authentication, and n8n automation APIs.

For the system overview and UI setup, see the [root README](../README.md) and [frontend README](../frontend/README.md).

## Requirements

- Python 3.12
- Gemini API key
- Neo4j for graph and hybrid research queries
- Persistent ChromaDB storage for literature and document vectors
- SQLite included with Python

Optional:

- n8n for scheduled ingestion, digests, and Slack events
- A GPU for faster local reranking and embeddings

## Install

From the repository root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e .
```

For the Colab-oriented collection script:

```powershell
python -m pip install -e ".[colab]"
```

---

## Environment Configuration

Create or update the project-root `.env`. This file is ignored by Git.

```dotenv
# Gemini
GEMINI_API_KEY=your-gemini-key
GEMINI_DECISION_MODEL=gemini-decision-2
GEMINI_DECISIONS_ENABLED=true
GEMINI_DECISION_ROUTING_ENABLED=true
PAPERTRAIL_DECISION_MIN_CONFIDENCE=0.65
PAPERTRAIL_DECISION_YES_THRESHOLD=0.75
PAPERTRAIL_DECISION_NO_THRESHOLD=0.25

# Retrieval
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your-neo4j-password
CHROMA_PERSIST_DIR=./chroma_db
EMBEDDING_MODEL_NAME=BAAI/bge-small-en-v1.5

# Agent
PAPERTRAIL_AGENT_MODE=router
PAPERTRAIL_REACT_MODEL=
PAPERTRAIL_VERIFY_CLAIMS=true

# API/UI
FRONTEND_ORIGIN=http://localhost:5173
PAPERTRAIL_USERNAME=admin
PAPERTRAIL_PASSWORD=change-this-password
PAPERTRAIL_AUTH_DISABLED=false

# SQLite
CHAT_HISTORY_DB=./data/chat_history.sqlite3
KNOWLEDGE_DB=./data/knowledge.sqlite3

# Automation
PAPERTRAIL_AUTOMATION_KEY=
PAPERTRAIL_WEBHOOK_TOKEN=
PAPERTRAIL_INGEST_MAX_PAPERS=100
PAPERTRAIL_INGEST_MAX_LLM=25
PAPERTRAIL_INGEST_MODEL=
N8N_WEBHOOK_URL=
```

### Configuration notes

- `CHROMA_PERSIST_DIR` is resolved relative to the backend working directory. The default is the backend-local `chroma_db/` directory.
- `CHAT_HISTORY_DB` stores conversations and watchlist/feedback tables. Relative paths resolve under the backend package root.
- `KNOWLEDGE_DB` stores workspaces, uploaded documents, and ingestion jobs.
- Missing automation secrets are generated automatically on first startup and appended to the project `.env`.
- Basic authentication defaults to `admin` / `admin` if credentials are unset. Always replace both values before network exposure.
- `PAPERTRAIL_AUTH_DISABLED=true` disables UI authentication and chat rate limiting. It is intended only for isolated local/test use.
- Gemini model IDs are cataloged in `src/papertrail/gemini_models.json`.

---

## Run

From `backend/`:

```powershell
python -m uvicorn papertrail.api:app --reload
```

The API is available at `http://127.0.0.1:8000`.

Interactive CLI:

```powershell
python -m papertrail.main
```

---

## Core Components

- `api.py` - FastAPI application, chat, conversation, workspace, document, model, health, and streaming routes
- `agent.py` - LangGraph research and workflow routing engine
- `decisions/` - Gemini intent classification and decision schemas
- `graph_store.py` - Neo4j connection and graph import/query helpers
- `vector_store.py` - ChromaDB paper index and embedding model
- `tools/` - Fixed graph/vector tool registry and read-only graph search contracts
- `chat_store.py` - Conversation and message SQLite persistence
- `knowledge/` - Workspace and document SQLite/Chroma repository
- `ingestion/` - PDF/DOCX/text parsing, chunking, embedding, and indexing
- `automation/` - n8n paper ingestion, watchlists, digests, feedback, events, and API-key protection
- `gemini.py` - Transient Gemini retry and token usage helpers
- `gemini_models.json` - Frontend model catalog

---

## Agent Behavior

### Workflow routing

The agent supports manual and automatic workflows:

- **General**: Gemini model knowledge
- **Research**: graph/semantic/hybrid academic retrieval
- **Documents**: workspace document chunk retrieval
- **Data**: clarification because dataset execution is not implemented
- **Web**: general mode with live-web limitations; live web retrieval is not implemented
- **Auto**: Gemini intent classification plus heuristic fallback

The decision model can classify task type, current-web need, workspace-source need, calculation need, complexity, and clarification need. The response trace identifies whether the decision model, heuristic fallback, or a manual mode was used.

### Literature retrieval

Router mode creates a validated plan:

- `graph`, `semantic`, or `hybrid`
- Graph intent: `search`, `author_papers`, or `paper_details`
- A standalone semantic query
- Graph terms or specific author/paper identifiers

ReAct mode uses a fixed tool registry:

- `search_abstracts`
- `search_graph`
- `author_papers`
- `paper_details`
- `finish_search`

Model-generated Cypher is never executed. Graph tools run bounded parameterized read queries.

For hybrid retrieval, graph and semantic operations run concurrently. Candidate lists are merged with Reciprocal Rank Fusion, graph neighborhoods are expanded conditionally, and `BAAI/bge-reranker-base` reranks the candidates.

Evidence grading may trigger exactly one distinct rewritten query. The workflow stops repeated or unnecessary retries and returns an HTTP `422` when no citable evidence remains. Partial evidence is allowed, but synthesis must state missing facets.

Every answer claim must cite retrieved paper IDs. Claims are then optionally verified against cited abstracts. Unsupported or uncertain claims are removed; an abstention is returned if none can be verified. Set `PAPERTRAIL_VERIFY_CLAIMS=false` to disable verification.

### Document retrieval

Document uploads are processed in the background:

1. Save the original file.
2. Detect PDF, DOCX, TXT, or Markdown.
3. Extract text and page metadata.
4. Split text into chunks.
5. Embed chunks with the configured SentenceTransformer.
6. Store vectors in the `knowledge_chunks` ChromaDB collection.
7. Mark the document as indexed or failed.

Document answers search the workspace by semantic similarity and cite chunk IDs as document evidence.

---

## Main API Routes

Authentication is Basic for UI routes unless `PAPERTRAIL_AUTH_DISABLED=true`.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/health` | API and Neo4j availability |
| GET | `/api/models` | Gemini model catalog |
| GET/POST | `/api/conversations` | List or create conversations |
| GET/DELETE | `/api/conversations/{id}` | Load or delete a conversation |
| POST | `/api/chat` | Non-streaming chat |
| POST | `/api/chat/stream` | SSE progress and final result |
| GET/POST | `/api/workspaces` | List/create workspaces |
| POST/GET | `/api/documents` | Upload or list documents |
| GET | `/api/documents/{id}` | Document metadata |
| POST | `/api/documents/{id}/reindex` | Requeue ingestion |
| GET | `/api/jobs/{id}` | Ingestion job status |
| GET/POST | `/api/watchlist` | List or add research topics |
| DELETE | `/api/watchlist/{id}` | Remove a research topic |
| POST | `/api/feedback` | Record answer feedback |

`/api/chat` and `/api/chat/stream` accept:

```json
{
  "message": "Which papers compare graph neural networks and transformers?",
  "conversation_id": "conversation-id",
  "model_id": "gemini-3.8-flash",
  "decision_model_id": "gemini-decision-2",
  "agent_mode": "router",
  "mode": "research",
  "workspace_id": "research",
  "retry": false
}
```

Chat text is limited to 4,000 characters. Router mode has a six logical model-call budget. ReAct mode allows ten model calls, four tool-selection steps, and three tool calls per step, with a 30-second tool loop. Gemini calls permit up to three transient retry attempts.

The stream sends `progress`, `tool_call`, `result`, and `error` SSE events. An answer is withheld until synthesis and optional verification finish. Disconnecting the browser does not cancel the server-side agent.

---

## Automation API

Automation routes require `X-API-Key: $PAPERTRAIL_AUTOMATION_KEY`.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/automation/ping` | Credential check |
| POST | `/api/automation/ingest` | Ingest paper records into ChromaDB and Neo4j |
| GET | `/api/automation/digest` | List unseen papers for active watchlist topics |
| POST | `/api/automation/digest/ack` | Mark digest papers as seen |
| GET | `/api/automation/topics` | List active topics |
| POST | `/api/automation/ask` | One-shot grounded Q&A without chat persistence |

Example automation ask request:

```json
{
  "question": "What is retrieval-augmented generation?",
  "model_id": "gemini-3.8-flash",
  "agent_mode": "router"
}
```

Paper ingestion supports up to 500 records per payload. The configured cost limit defaults to 25 Gemini concept-extraction calls. Chroma and Neo4j upserts are idempotent.

Automation events are sent to `N8N_WEBHOOK_URL` when configured, with `X-PaperTrail-Token` set to `PAPERTRAIL_WEBHOOK_TOKEN`. See [n8n/README.md](../n8n/README.md).

---

## Data Preparation

Generated and downloaded data belongs under `../data/` or the configured persistent paths.

Graph triples:

```powershell
python -m papertrail.graph_store --import ../data/graph_triples.json
```

Precomputed paper vectors:

```powershell
python -m papertrail.vector_store --import ../data/arxiv_vectors.parquet
```

Create triples from paper JSON:

```powershell
python -m papertrail.graph_extractor --input ../data/raw_arxiv_papers.json --output ../data/graph_triples.json
```

Embedding generation is intended for a compute host with SentenceTransformers and a GPU if available. Artifact schemas are in [data/README.md](../data/README.md).

---

## Persistence

Default stores:

| Store | Default |
| --- | --- |
| Conversations | `backend/data/chat_history.sqlite3` |
| Watchlist and feedback | Tables in `chat_history.sqlite3` |
| Workspaces and documents | `backend/data/knowledge.sqlite3` |
| Uploaded files | `backend/data/uploads/<workspace-id>/` |
| Paper vectors | `CHROMA_PERSIST_DIR`, collection `arxiv_papers` |
| Document vectors | `CHROMA_PERSIST_DIR`, collection `knowledge_chunks` |

All SQLite databases and uploaded/generated files are local state and are ignored by Git.

---

## Tests

With the backend environment active:

```powershell
python -m pytest tests -q
```

The suite covers API persistence, authentication, agent routing, tool boundaries, bounded retries, citation and answer formatting, document knowledge, and unavailable-service behavior without requiring live Gemini/Neo4j/ChromaDB calls.

Frontend SSE parsing is tested separately under `frontend/tests/`.

---

## Retrieval Evaluation

The benchmark is in `evals/questions.json`.

```powershell
python -m evals.run_eval --live --mode router
python -m evals.run_eval --live --mode react
```

`--live` is required because the evaluation calls Gemini and local databases. Reports default to `evals/results/router.json` and `evals/results/react.json`, including recall@5, MRR@5, citation validity, abstention behavior, call counts, latency, token usage, errors, and corpus hashes.

---

## Deployment and Security

- Use a least-privilege Neo4j account.
- Restrict Neo4j and ChromaDB ports to trusted processes.
- Replace default UI credentials.
- Keep Gemini, automation, and webhook secrets out of source control.
- Set `FRONTEND_ORIGIN` to the exact frontend browser origin.
- Require HTTPS and stronger authentication for internet-facing deployments.
- Claim verification is model-assisted and should not replace source review.
