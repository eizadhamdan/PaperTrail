# PaperTrail

> A research assistant that combines knowledge-graph traversal and semantic paper search to answer questions about academic literature.

PaperTrail connects structured paper relationships (authors, categories, and methods) with unstructured abstract text. The Python backend uses **LangGraph** for bounded workflow orchestration, **Neo4j** for graph queries, **ChromaDB** for semantic retrieval, **BAAI/bge-reranker-base** for neural reranking, and **Google Gemini** for structured planning, evidence grading, grounded synthesis, and claim verification. A separate **React** frontend communicates with the backend over HTTP.

---

## Architecture & System Overview

```text
+----------------------------------------------------------------------------------+
|                               PHASE 1: INGESTION                                 |
|                                                                                  |
|  [ OpenAlex API ] ---> Fetch Metadata & Abstracts                                |
|                           |                                                      |
|                           +---> [ Gemini API ] --------> Extract Graph Triples   |
|                           |                               (Nodes & Edges)        |
|                           |                                      |               |
|                           v                                      v               |
|            [ SentenceTransformers (T4 GPU) ]              [ Neo4j Local ]        |
|                           |                             (Graph DB Ingestion)     |
|                           v                                                      |
|                  [ ChromaDB Local ]                                              |
|                (Vector DB Ingestion)                                             |
+----------------------------------------------------------------------------------+

+-----------------------------------------------------------------------------------+
|                        PHASE 2: LANGGRAPH ORCHESTRATION ENGINE                    |
|                                                                                   |
|                                [ User Input Query ]                               |
|                                          |                                        |
|                                          v                                        |
|                                [ Structured Planner ]                            |
|                        (Typed route and graph-tool intent)                       |
|                                          |                                        |
|                        +-----------------+-----------------+                      |
|                        |                                   |                      |
|                        v                                   v                      |
|               [ Graph Retrieval ]                 [ Semantic Retrieval ]          |
|           (Fixed read-only tools)                 (ChromaDB Dense Search)         |
|                        |                                   |                      |
|                        +------- Hybrid runs in parallel -------+                 |
|                                          |                                        |
|                                          v                                        |
|                                 [ Candidate Fusion ]                              |
|                            (Reciprocal Rank Fusion - RRF)                         |
|                                          |                                        |
|                                          v                                        |
|                      [ Conditional Graph Expansion ]                             |
|                                          |                                        |
|                                          v                                        |
|                                [ Cross-Encoder Reranker ]                         |
|                           (BAAI/bge-reranker-base Scoring)                        |
|                                          |                                        |
|                                          v                                        |
|                                [ Evidence Grader ]                                |
|                    (One bounded query rewrite when helpful)                      |
|                           | sufficient / retry cap                                |
|                           v                                                       |
|             [ Synthesis ] ---> [ Optional Claim Verification ]                   |
+-----------------------------------------------------------------------------------+
```

---

## Tech Stack

| Layer | Technology | Execution Environment |
| --- | --- | --- |
| **Workflow Orchestration** | LangGraph (`StateGraph`) | Local Python process |
| **LLM Planning & Optional Verification** | Google Gemini API (`google-genai`) | Cloud API |
| **Data Collection** | OpenAlex-based collection script and JSON paper artifacts | Colab-oriented pipeline / local files |
| **Embeddings** | `BAAI/bge-small-en-v1.5` | Google Colab (T4 GPU) / Local |
| **Neural Reranking** | `BAAI/bge-reranker-base` (Cross-Encoder) | Local Python process / GPU |
| **Vector Database** | ChromaDB (Persistent Disk Mode) | Local Machine |
| **Graph Database** | Neo4j Community (Docker Container) | Local Machine (`localhost:7687`) |
| **Backend API** | FastAPI + Uvicorn | Local Python process |
| **Frontend** | React, TypeScript, Vite | Browser / Node.js development server |

---

## Core Concepts

### GraphRAG & LangGraph Orchestration

Retrieval-Augmented Generation (RAG) grounds language models in structured facts and textual evidence. PaperTrail uses **LangGraph (`StateGraph`)** to route a question to graph, semantic, or hybrid retrieval. Hybrid retrieval runs independent tools concurrently; the workflow then fuses and reranks candidates, grades evidence, and permits at most one focused retry. The workflow caps Gemini usage at six logical model calls per query (including optional verification) and allows up to three transient attempts per call. It has explicit termination paths for weak or absent evidence rather than looping indefinitely.

The chat UI streams workflow progress as server-sent events, including retrieval steps and evidence-grading retries, then displays the answer only after its claims have been validated. Answer text is intentionally not streamed, so unverified claims are never shown as a partial answer. Closing the page stops the browser from receiving progress but does not cancel the in-flight agent or Gemini calls on the server.

### Knowledge Graph

A knowledge graph represents entities as **nodes** and their connections as **relationships**. PaperTrail models `Paper`, `Author`, `Category`, and `Concept` nodes. Relationships include `AUTHORED`, `IN_CATEGORY`, and `USES_METHOD`. Neo4j stores this structure, and Cypher expresses multi-hop traversals such as "which authors published in this category using a specific AI concept?"

### Candidate Fusion & Graph Expansion

* **Reciprocal Rank Fusion (RRF):** Merges independent candidate rank lists from Neo4j (structural traversal) and ChromaDB (semantic vector search) into a unified score list without requiring normalized similarity scales.
* **1-Hop Neighborhood Graph Expansion:** When graph retrieval is selected, expands fused candidate paper IDs in Neo4j to retrieve metadata (co-authors, categories, and extracted concepts). Semantic-only requests skip graph access.

### Cross-Encoder Neural Reranking

Candidate payloads containing paper titles, concepts, and abstract text are scored against the user query using a dedicated Cross-Encoder model (`BAAI/bge-reranker-base`). Unlike bi-encoder embeddings, the cross-encoder performs joint self-attention across the query and document payload simultaneously to accurately re-order the top $N$ candidates by neural relevance.

### Grounded Answer Synthesis

The top reranked evidence payloads are formatted into a strict context prompt for Gemini. Every output statement must cite one or more exact paper IDs present in the allowed evidence. Citation IDs are always validated. Claim verification is enabled by default; set `PAPERTRAIL_VERIFY_CLAIMS=false` to disable classification of claims as supported, unsupported, or uncertain against cited abstracts. Unsupported and uncertain claims are excluded; if no claims can be verified, PaperTrail returns an explicit abstention. This model-assisted check is not a substitute for reviewing the cited papers.

---

## Data Pipeline

The pipeline starts with paper metadata and abstracts, enriches each paper with author/category/method relationships, and produces dense embeddings of abstract text. Graph triples are imported into Neo4j; precomputed embeddings are imported into the persistent ChromaDB collection named `arxiv_papers`. The existing `data/README.md` documents the artifact fields and formats. The paper-collection script is Colab-oriented, while local extraction and database import utilities live in `backend/src/PaperTrail/`.

The repository may not contain every generated artifact: embedding Parquet files and the persistent Chroma index are local/generated data and should be provisioned for the environment. Neo4j must be running and hydrated for graph or hybrid retrieval; semantic-only requests use ChromaDB without requiring Neo4j.

---

## Run the Application

The backend and frontend have separate setup and run guides:

- [Backend setup and API guide](backend/README.md)
- [Frontend setup and development guide](frontend/README.md)

For a local chat session, start the FastAPI server from `backend/`, then start Vite from `frontend/`. The frontend is served at <http://localhost:5173> and the API defaults to <http://127.0.0.1:8000>.

---

## Application Screenshots

### Start a conversation

The landing page offers example queries, a query box, and access to previous conversations.

![PaperTrail landing page](pictures/picture_1.png)

### Example 1: 

![PaperTrail response about graph neural networks](pictures/picture_2.png)

### Example 2: 

![PaperTrail response about retrieval-augmented generation](pictures/picture_3.png)

---

## Example Interaction

**User Query:**

> *"Which researchers are collaborating on Graph Neural Networks, and what key techniques are they using in their recent abstracts?"*

**LangGraph Execution Pipeline:**

1. **Structured Planning:** Gemini selects graph, semantic, or hybrid retrieval and a typed graph-tool intent. The model does not generate executable Cypher.
2. **Conditional Retrieval:** The workflow calls only the selected retrieval tools; graph and semantic calls run concurrently for hybrid questions.
3. **Fusion and Enrichment:** RRF combines available candidate lists. Graph metadata is expanded only for graph/hybrid routes.
4. **Reranking and Grading:** A cross-encoder ranks evidence, then Gemini checks whether it addresses the question and identifies missing facets.
5. **Bounded Retry:** If a distinct, focused rewrite can help, retrieval runs once more; repeated queries and further attempts stop.
6. **Grounded Answer:** Gemini synthesizes claims with retrieved source IDs. IDs are always checked; claims can optionally be verified against cited abstracts.

The live checklist shows the selected route and retrieval steps while the retrieval panel preserves the attempt history, evidence grades, source records, and verification outcomes.

---
