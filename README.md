# PaperTrail

PaperTrail is a full-stack AI research workspace for asking grounded questions about academic literature and uploaded documents. It combines Gemini-based intent routing, LangGraph orchestration, Neo4j graph retrieval, ChromaDB semantic retrieval, reranking, evidence grading, citation validation, and optional claim verification.

The repository contains:

- A React + TypeScript chat frontend
- A FastAPI and LangGraph backend
- SQLite persistence for conversations, watchlist topics, feedback, and document metadata
- PDF, DOCX, TXT, and Markdown document ingestion
- A Neo4j knowledge graph and two ChromaDB collections
- n8n workflows for paper ingestion, daily digests, Slack delivery, and event handling

---

## Features

### Research chat

- Persistent conversations with create, open, delete, and follow-up behavior
- Server-sent workflow progress without streaming unverified answer text
- Gemini model selection from a configurable catalog
- Router and ReAct agent modes
- Structured decision-model traces with task and routing probabilities
- Graph, semantic, or hybrid paper retrieval
- Reciprocal Rank Fusion, graph neighborhood expansion, and cross-encoder reranking
- One bounded query retry when evidence is missing or incomplete
- Citation-ID validation and optional claim-level verification
- Explicit abstention when no citable or verifiable evidence remains
- Token usage, tool calls, timings, retry history, graph queries, and source records in the evidence panel

### Workflow modes

The frontend composer provides **Auto**, **General**, **Research**, **Documents**, **Data**, and **Web** modes.

| Mode | Behavior |
| --- | --- |
| Auto | Uses a Gemini decision model to classify the request and route to a suitable workflow |
| General | Answers with model knowledge using conversation history; it does not invent citations |
| Research | Runs the literature GraphRAG workflow |
| Documents | Searches uploaded document chunks in the selected workspace |
| Data | Clarifies or requests the data needed for analysis; data execution is not yet implemented |
| Web | General answer mode that states live-web limitations; live web search is not implemented |

Manual mode selection overrides automatic intent routing. Decision-model routing is shown in the retrieval evidence panel.

### Document workspaces

- Default workspaces: Research, Documents, Development, and Data Analysis
- Upload PDF, DOCX, TXT, or Markdown files
- Background parsing, chunking, embedding, and indexing
- Workspace-scoped semantic document search
- Page and source metadata in evidence records
- Document status, chunk count, delete, and reindex operations

Document answers cite workspace evidence as `[D1]`, `[D2]`, and so on.

### Watchlists and automation

- Add up to 50 unique research topics
- Store recently seen papers per topic
- Generate a daily digest containing only newly ingested papers
- Ingest paper metadata and abstracts into ChromaDB and Neo4j
- Optionally extract paper concepts with Gemini
- Send automation events to n8n
- Ask one-shot grounded questions through an API
- Record positive and negative answer feedback

The n8n integration includes daily ingestion, topic digests, event inbox, and Slack chatbot workflows. See [n8n/README.md](n8n/README.md).

### Security and operations

- Basic UI authentication is enabled by default
- Browser-origin CORS configuration
- Chat rate limiting
- Read-only Neo4j graph-tool contracts with bounded, parameterized Cypher
- Automation API-key protection
- Webhook-token support
- Request IDs and structured backend logging
- Optional retry endpoint for unanswered chat messages
- Retryable server errors for Gemini and retrieval outages

---

## Architecture

```text
React / Vite
  |  HTTP + SSE
  v
FastAPI
  |-- Conversation and document SQLite stores
  |-- Basic UI authentication and chat rate limiting
  |-- LangGraph agent
  |     |-- Intent/decision routing
  |     |-- Router or ReAct retrieval mode
  |     |-- Neo4j graph retrieval
  |     |-- ChromaDB semantic retrieval
  |     |-- RRF fusion and cross-encoder reranking
  |     |-- Evidence grading and bounded retry
  |     `-- Grounded synthesis and claim verification
  |-- Workspace document ingestion
  `-- Watchlist, feedback, and n8n automation endpoints

External systems:
  Gemini API
  Neo4j
  ChromaDB
  n8n / Slack
```

### Literature retrieval

PaperTrail is grounded in structured and unstructured evidence:

- **Neo4j** stores `Paper`, `Author`, `Category`, and `Concept` nodes plus authored, category, and method relationships.
- **ChromaDB `arxiv_papers`** stores paper abstracts and precomputed embeddings.
- **The agent** chooses graph, semantic, or hybrid retrieval.
- **RRF** combines graph and vector result rankings.
- **A cross-encoder** reranks the strongest candidates with `BAAI/bge-reranker-base`.
- **Gemini** grades evidence, performs one focused retry if needed, and synthesizes cited claims.
- **Claim verification** checks generated claims against cited abstracts and removes unsupported or uncertain statements.

### Document retrieval

Uploaded files are parsed and chunked, embedded with `BAAI/bge-small-en-v1.5`, and stored in the `knowledge_chunks` ChromaDB collection. Document searches are scoped by workspace and return source title, type, page, and excerpt metadata.

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| Frontend | React 19, TypeScript, Vite 7, Tailwind CSS 4 |
| Backend | Python 3.12, FastAPI, Uvicorn |
| Agent | LangGraph, Google Gemini (`google-genai`) |
| Graph database | Neo4j 5 |
| Vector databases | ChromaDB with persistent storage |
| Embeddings | `BAAI/bge-small-en-v1.5` |
| Reranking | `BAAI/bge-reranker-base` |
| Persistence | SQLite |
| Document parsing | PyMuPDF, python-docx, plain text |
| Automation | n8n, Slack |

---

## Prerequisites

- Python 3.12
- Node.js 20.19+, 22.12+, or 24+
- npm
- A Gemini API key
- Neo4j for graph and hybrid literature retrieval
- Persistent ChromaDB paper and document indexes

Semantic-only literature queries require ChromaDB. Graph and hybrid literature queries require Neo4j. Document Q&A requires uploaded documents and the local document collection.

---

## Quick Start

### 1. Configure environment variables

Create the project-root `.env`:

```dotenv
GEMINI_API_KEY=your-gemini-key

NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your-neo4j-password

CHROMA_PERSIST_DIR=./chroma_db
EMBEDDING_MODEL_NAME=BAAI/bge-small-en-v1.5
FRONTEND_ORIGIN=http://localhost:5173

PAPERTRAIL_USERNAME=admin
PAPERTRAIL_PASSWORD=change-this-password
PAPERTRAIL_AGENT_MODE=router
PAPERTRAIL_VERIFY_CLAIMS=true

GEMINI_DECISION_MODEL=gemini-decision-2
GEMINI_DECISIONS_ENABLED=true
GEMINI_DECISION_ROUTING_ENABLED=true
```

On first backend startup, missing `PAPERTRAIL_AUTOMATION_KEY` and `PAPERTRAIL_WEBHOOK_TOKEN` values are generated and appended to `.env`. Existing values are preserved.

### 2. Start Neo4j and load paper data

Start Neo4j and hydrate the graph and ChromaDB indexes. Repository data files and import commands are documented in [backend/README.md](backend/README.md) and [data/README.md](data/README.md).

### 3. Start the backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e .
python -m uvicorn papertrail.api:app --reload
```

The API runs at `http://127.0.0.1:8000`.

### 4. Start the frontend

In another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173` and sign in with `PAPERTRAIL_USERNAME` and `PAPERTRAIL_PASSWORD`.

---

## Main Data Stores

| Store | Default location | Purpose |
| --- | --- | --- |
| Chat, watchlist, feedback | `backend/data/chat_history.sqlite3` | Conversations and automation metadata |
| Knowledge documents | `backend/data/knowledge.sqlite3` | Workspaces, uploaded documents, and ingestion jobs |
| Document uploads | `backend/data/uploads/` | Original uploaded files |
| ChromaDB | `CHROMA_PERSIST_DIR` | Paper and document embeddings |
| Neo4j | `NEO4J_URI` | Academic paper graph |

Generated SQLite, upload, Chroma, and data files are local state and should not be committed.

---

## Testing

Backend:

```powershell
cd backend
python -m pytest tests -q
```

Frontend:

```powershell
cd frontend
npm test
npm run build
```

---

## Component Guides

- [Backend setup, environment, API, ingestion, evaluation](backend/README.md)
- [Frontend setup, UI features, and build](frontend/README.md)
- [n8n installation and workflow configuration](n8n/README.md)
- [Paper data artifacts and schemas](data/README.md)

---

## Safety and Limitations

PaperTrail is an evidence-grounded research assistant, not a guarantee of factual correctness. Cross-encoder reranking and claim verification are probabilistic. Verify important findings against the original paper abstracts and documents. The UI and API should not be exposed to untrusted networks without additional authentication, authorization, TLS, and network controls.
