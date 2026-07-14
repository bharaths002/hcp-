# AI-First HCP CRM — Log Interaction Module

An AI-first CRM module for pharmaceutical field sales reps to log Healthcare
Professional (HCP) interactions via either a conversational chat interface
or a traditional structured form — both backed by the same LangGraph agent
and database.

## Overview

Field reps need to log every HCP interaction (meetings, calls, samples
distributed, sentiment, follow-ups) quickly and accurately. This project lets
a rep simply **describe** the interaction in plain English — the AI agent
extracts structured data, resolves the HCP, asks clarifying questions when
something's missing or ambiguous, shows a summary for confirmation, and only
then persists it. The same data can also be entered via a traditional form
for reps who prefer it, or for later editing/reporting.

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React + Redux Toolkit + TypeScript (Vite) |
| Backend | Python, FastAPI |
| AI Agent Framework | LangGraph |
| LLM | Groq — `openai/gpt-oss-20b` (primary), `openai/gpt-oss-120b` (fallback) |
| Database | PostgreSQL (SQLAlchemy async ORM, Alembic migrations) |
| Conversation Memory | LangGraph's Postgres checkpointer |

## Why PostgreSQL

- **Native ENUM types** for `interaction_type`, `sentiment`, and `source` give
  database-level validation matching the UI's fixed dropdown/radio options —
  invalid values are rejected at the DB layer, not just in application code.
- **JSONB columns** for `materials_shared`, `samples_distributed`, and
  `follow_up_actions` let us store variable-shaped, queryable structured data
  (e.g. `[{"name": "...", "quantity": 5}]`) without needing a rigid separate
  schema for every possible material/sample type — a lighter-weight design
  appropriate for this project's scope, with a clear upgrade path to
  dedicated catalog tables later if needed.
- **LangGraph's official Postgres checkpointer** (`langgraph-checkpoint-postgres`)
  needs a real relational database to persist multi-turn conversation state
  (so a chat survives a page refresh) — reusing the same Postgres instance
  for both app data and agent memory keeps the infrastructure simple.

## The LangGraph Agent

### Role
The agent manages the entire lifecycle of logging an HCP interaction through
natural conversation: understanding free-text input, resolving ambiguous HCP
names, tracking what's still missing, asking for it, showing a summary before
committing anything to the database, and handling corrections/edits
afterward — all without ever guessing on missing or ambiguous data.

### Conversation Flow
```
classify_intent
    |-- provide_info --> extract_interaction -> resolve_hcp -> ask_or_confirm --> (end turn)
    |-- confirm       --> log_interaction (or edit_interaction, if already
    |                      logged this session) -> suggest_followups --> (end turn)
    |-- edit_request  --> edit_flow --> (end turn)
    |-- cancel        --> cancel_node --> (end turn)
    `-- other         --> other_node --> (end turn)
```
Each HTTP request to `/api/chat` is one graph invocation. Conversation state
(chat history, in-progress draft, whether we're awaiting a yes/no) persists
across requests via the Postgres checkpointer, keyed by a `thread_id`.

### The 5 Tools

1. **`find_hcp`** — Resolves a rep's typed HCP name (e.g. "Dr. Sharma") against
   the database via fuzzy matching. Returns multiple matches when ambiguous
   so the agent can ask the rep to disambiguate, rather than guessing wrong —
   a misattributed interaction is a real data-integrity problem for a CRM.

2. **`log_interaction`** *(mandatory)* — Persists a new interaction record.
   Entity extraction happens in a separate step (`extract_interaction_node`,
   an LLM call) *before* this tool runs: free text like "Met Dr. Sharma today,
   discussed OncoBoost, positive sentiment" is parsed into structured fields
   (HCP, type, datetime, topics, materials, samples, sentiment, outcomes,
   follow-ups), validated, shown to the rep as a summary, and only persisted
   after explicit confirmation — never on a first guess.

3. **`edit_interaction`** *(mandatory)* — Patches specific fields on an
   already-logged interaction (a PATCH, not a full overwrite — only fields
   the rep actually wants changed are touched). Used both when a rep
   corrects something before moving on ("actually make the sentiment
   positive") and when refining a draft further after it's already been
   logged once in the session.

4. **`get_interaction_history`** — Retrieves recent past interactions for a
   given HCP. Used for rep prep before a visit, and to resolve which
   interaction an edit request refers to when it isn't the one just logged
   in the current session.

5. **`suggest_follow_ups`** — Given a completed interaction's summary, asks
   the LLM to propose 2-4 concrete next actions (e.g. "Send the Phase III
   PDF," "Schedule a follow-up call in 2 weeks"). Kept separate from the
   rep's own `follow_up_actions` so the system always knows what the AI
   proposed versus what the rep actually accepted.

## Project Structure

```
backend/
  app/
    core/        # config, DB engine, LangGraph checkpointer, seed script
    models/      # SQLAlchemy models: HCP, Rep, Interaction
    agents/      # LangGraph state, nodes, tools, graph definition
    api/         # FastAPI routes (chat + structured-form paths)
    main.py      # FastAPI app entry point
  alembic/       # Database migrations
frontend/
  src/
    components/  # InteractionForm, AiAssistantChat, SavedInteractions, modals
    store/       # Redux slice — all app state + backend-calling thunks
    services/    # api.ts (HTTP calls), mappers.ts (frontend<->backend shape conversion)
```

## Setup & Running Locally

### Backend
```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Create `backend/.env` (see `.env.example`) with your Postgres credentials and
a [Groq API key](https://console.groq.com/keys).

```bash
alembic upgrade head             # creates tables
python -m app.core.seed          # seeds a mock rep + sample HCPs
uvicorn app.main:app --reload    # starts the API at http://localhost:8000
```

Interactive API docs: `http://localhost:8000/docs`

### Frontend
```bash
cd frontend
npm install
```

Create `frontend/.env`:
```
VITE_API_BASE_URL=http://localhost:8000/api
```

```bash
npm run dev                      # starts at http://localhost:5173
```

## Design Decisions Worth Noting

- **Single mock rep, no auth** — this project's scope treats reps as a
  single hardcoded identity rather than building full login/multi-tenancy,
  which was out of scope for the assignment's timeline.
- **Chat vs. form HCP handling differs on purpose**: the structured form
  auto-creates a new HCP record when no match is found (a rep can add a
  brand-new doctor on the spot); the chat path deliberately does *not* —
  letting an LLM silently invent a new HCP from a possibly-mistyped or
  misheard name is a real data-integrity risk, so it asks for clarification
  instead.
- **Draft vs. database separation**: the agent's in-memory "draft" (what's
  shown in chat and mirrored into the structured form) and the persisted
  database row are kept in sync explicitly at every point they diverge
  (e.g. after an edit), rather than assumed to always match.