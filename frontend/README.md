# PaperTrail Frontend

The frontend is a React 19 + TypeScript single-page application built with Vite 7 and Tailwind CSS 4. It provides the chat workspace, document library, workflow and model selectors, watchlist, live connection status, and expandable retrieval evidence.

For backend setup and API details, see the [backend README](../backend/README.md). For the overall system, see the [root README](../README.md).

## Requirements

- Node.js 20.19+, 22.12+, or 24+
- npm
- The FastAPI backend
- A modern desktop or mobile browser

## Install and Run

From `frontend/`:

```powershell
npm ci
npm run dev
```

Open `http://localhost:5173`. The Vite development server proxies `/api` to `http://127.0.0.1:8000`; the backend must be running separately.

Production build and preview:

```powershell
npm run build
npm run preview
```

The production bundle is written to `dist/`.

## API Configuration

Local development needs no frontend environment file because Vite proxies `/api`.

For a separately hosted backend, create `frontend/.env.local`:

```dotenv
VITE_API_URL=https://api.example.com
```

Set the backend `FRONTEND_ORIGIN` to the exact browser origin that serves this frontend. Vite variables are exposed to browser code; never place Gemini, Neo4j, or automation secrets in `VITE_*` variables.

The UI is protected by the backend Basic credentials in `PAPERTRAIL_USERNAME` and `PAPERTRAIL_PASSWORD`. The default credentials are `admin` / `admin`; change them before exposing PaperTrail beyond a trusted local environment.

---

## Features

### Chat workspace

- Create, open, delete, and persist conversations
- `Ctrl+K` / `Cmd+K` shortcut for a new conversation
- Multiline, 4,000-character prompt composer
- Prompt suggestions on the welcome screen
- Markdown and GitHub-Flavored Markdown rendering
- Pending-message and loading indicators
- Retry and dismiss controls for failed messages
- Stop/abort response waiting
- Helpful/unhelpful feedback buttons
- Responsive desktop, mobile, and collapsed-sidebar layouts

Answer text is not streamed from the backend. The UI first receives workflow progress and then renders the completed, synthesized response.

Stopping the browser stream stops waiting for events; it does not cancel the in-flight agent or Gemini request on the backend.

### Workflow modes

The composer provides:

| Mode | UI behavior |
| --- | --- |
| Auto | Uses backend intent classification |
| General | General model answer |
| Research | Literature GraphRAG |
| Documents | Searches the selected document workspace |
| Data | Clarification for data analysis; dataset execution is not yet available |
| Web | General mode with live-web limitations; live retrieval is not yet available |

### Model selection

The top bar contains:

- **Select LLM** - loaded from `GET /api/models`
- **Decision model** - `gemini-decision-1` or `gemini-decision-2`

The selected answer model is persisted in browser local storage and sent with chat requests. The decision model controls automatic intent routing.

### Research evidence

Each assistant response includes an expandable **Retrieval evidence** panel:

- Answer basis and task/workflow metadata
- Selected graph/semantic/hybrid route
- Graph and vector result counts
- Retrieved paper IDs, titles, dates, and excerpts
- Graph-expanded records
- Rejected or retried queries
- Evidence grades and missing facets
- Reranked candidates
- Tool calls, timing, errors, and model usage
- Decision-model probabilities and fallback status
- Citation IDs and claim verification status
- One or more bounded retrieval attempts

The evidence view supports source inspection but does not prove that an original paper supports every generated claim. The UI disclaimer advises checking important findings directly.

### Document workspace

The Documents view provides:

- Default and custom workspace tabs
- PDF, DOCX, TXT, and Markdown uploads
- Upload progress state
- Document title, format, status, and chunk count
- Reindex/delete behavior exposed through backend APIs
- Workspace selection for follow-up document questions

Supported file types are `.pdf`, `.docx`, `.txt`, `.md`, and `.markdown`.

When a document is uploaded, the frontend refreshes the document list. Processing continues in a FastAPI background task.

### Watchlist

The sidebar watchlist supports:

- Add a topic of at least three characters
- Remove a topic
- Display up to 50 topics
- Duplicate-topic and limit feedback
- n8n digest integration through the backend

The watchlist is shared with the automation database, not stored separately in the browser.

### Connection and authentication

The sidebar reports:

- Backend availability
- Neo4j/knowledge graph availability
- API outages and degraded graph status

When the backend returns `401`, the app opens a sign-in dialog and stores Basic credentials in browser local storage through the HTTP wrapper. On `503` graph errors, the UI reports that Neo4j is unavailable.

---

## API Communication

The frontend uses:

- `GET /api/health`
- `GET /api/models`
- `GET /api/conversations`
- `POST /api/conversations`
- `GET /api/conversations/{id}`
- `DELETE /api/conversations/{id}`
- `POST /api/chat/stream`
- `POST /api/chat`
- `GET /api/workspaces`
- `POST/GET /api/documents`
- `GET/DELETE /api/documents/{id}`
- `GET/POST /api/watchlist`
- `DELETE /api/watchlist/{id}`
- `POST /api/feedback`

The SSE client parses `text/event-stream` chunks and exposes:

- `progress` node events
- `tool_call` ReAct events
- `result` final chat response
- `error` streamed failures

Conversation history is loaded by the backend; chat requests do not allow the browser to provide or overwrite server history.

---

## Source Layout

- `src/App.tsx` - views, auth dialog, and top-level state
- `src/components/chat/` - composer, welcome screen, messages, progress, and mode selector
- `src/components/evidence/` - decision trace and retrieval evidence
- `src/components/layout/` - sidebar, top bar, about page, documents view
- `src/components/sidebar/` - conversations, watchlist, and connection status
- `src/components/ui/` - reusable banner and icon controls
- `src/hooks/` - chat, conversations, models, decision model, and health state
- `src/lib/api.ts` - typed API and SSE client
- `src/lib/http.ts` - credential and fetch wrapper
- `src/lib/watchlist.ts` - watchlist and feedback requests
- `src/styles.css` - responsive visual system
- `vite.config.ts` - React plugin and local API proxy

---

## Tests

Run frontend tests:

```powershell
npm test
```

The current Node test suite validates SSE chunk parsing. The frontend should also be exercised with `npm run build`, the backend running, and browser-level interaction checks for chat, documents, watchlist, login, and evidence rendering.

---

## Build and Preview

```powershell
npm run build
npm run preview
```

`npm run build` runs the TypeScript project build and Vite production build. Preview serves `dist/` through Vite.
