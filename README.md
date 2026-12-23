# Devora AI

An AI software engineering platform: an agent that reads a real project, plans,
edits files, runs commands and tests, and reports what it actually verified.

This repository is the **first milestone** — a working vertical slice:

- **Backend** (FastAPI + Pydantic + SQLAlchemy + SQLite) with the module layout
  the product needs.
- **AI Core** — provider-independent model access with tool calling and context
  management. Any OpenAI-compatible endpoint works.
- **Agent Engine** — the controlled loop:
  Understand → Plan → Execute → Observe → Verify → Report.
- **Frontend** — React + TypeScript + Tailwind + Monaco, packaged with Tauri 2.
- **Tests** — 63 backend tests covering the security guards, engines, agent loop
  and API.

---

## 1. Quick start

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env          # then set DEVORA_MODEL and DEVORA_API_KEY
uvicorn devora.main:app --reload --port 8000
```

Before the first run, build the sandbox the agent's commands execute in
(from the repository root):

```bash
docker build -t devora-sandbox sandbox/
```

Commands in the sandbox have no network, so add your project's dependencies to
`sandbox/Dockerfile`. Under `docker compose` the backend cannot start sandbox
containers, so the agent can edit files but commands and tests fail.

- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/api/health
- Tests: `python -m pytest -q`

### Frontend (browser)

```bash
cd frontend
npm install
npm run dev        # http://127.0.0.1:1420
```

### Desktop shell (Tauri 2)

```bash
cd frontend
npm install
npm run tauri dev     # requires a Rust toolchain (rustup) on your machine
npm run tauri build   # produces a native installer for your OS
```

The Rust side is deliberately thin: the UI talks to the FastAPI backend over
HTTP and WebSocket, so the same code runs in a browser and in the desktop shell.

### Docker

```bash
export DEVORA_API_KEY=...   DEVORA_MODEL=...
docker compose up --build   # backend on :8000, UI on :1420
```

---

## 2. Configuration

All settings come from the environment with the `DEVORA_` prefix (see
`backend/.env.example`).

| Variable | Default | Purpose |
| --- | --- | --- |
| `DEVORA_PROVIDER` | `openai_compatible` | Provider factory name (see `ai_core/registry.py`) |
| `DEVORA_API_BASE_URL` | `https://api.openai.com/v1` | Chat-completions base URL |
| `DEVORA_API_KEY` | *(empty)* | Provider key — never logged, never returned by the API |
| `DEVORA_MODEL` | *(empty)* | Model id your provider exposes. **Required** to run the agent |
| `DEVORA_DATABASE_URL` | `sqlite:///./devora.db` | SQLAlchemy URL |
| `DEVORA_WORKSPACE_ROOT` | `./workspaces` | Root that confines all agent file access |
| `DEVORA_COMMAND_TIMEOUT_SECONDS` | `60` | Hard timeout per command |
| `DEVORA_MAX_OUTPUT_BYTES` | `100000` | Output cap per command |
| `DEVORA_REQUIRE_COMMAND_APPROVAL` | `true` | `run_command` and `git_commit` wait for your approval |
| `DEVORA_APPROVAL_TIMEOUT_SECONDS` | `300` | No answer in this time means rejected |
| `DEVORA_SANDBOX` | `docker` | `docker` isolates commands; `none` runs them on your machine |
| `DEVORA_MAX_AGENT_STEPS` | `12` | Model/tool iterations per task |
| `DEVORA_MAX_CONTEXT_TOKENS` | `24000` | Context budget before trimming |

With no model configured the run endpoint fails with **503** and a message
naming `DEVORA_MODEL` — it never pretends to have done the work.

---

## 3. Architecture

```
frontend/  React + TS + Tailwind + Monaco (Vite), Tauri 2 shell in src-tauri/
backend/
  devora/
    ai_core/                 provider interface, OpenAI-compatible client,
                             registry, context manager
    agent_engine/            orchestrator (the loop), state, prompts,
                             event bus, approval gates
    project_intelligence/    indexer + stack analyzer
    coding_engine/           file read/write/patch, project generator
    execution_engine/        bounded subprocess runner
    testing_engine/          test discovery + execution
    version_control_engine/  git status/diff/commit
    workspace_engine/        workspace + file tree, confined access
    security/                path guard, command policy
    tools/                   tool specs + handlers exposed to the model
    db/                      SQLAlchemy models, repositories, session
    schemas/                 Pydantic contracts (API <-> engines <-> UI)
    api/                     routes, websocket, service container
  tests/
```

Full detail, including the request lifecycle and the data model, is in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

### The agent loop

1. **Understand** — `ProjectIndexer` summarises the workspace (file listing,
   languages, frameworks, manifests). No guessing about the project.
2. **Plan** — the model returns a JSON plan of at most six steps, parsed into
   `PlanStep` objects and streamed to the UI.
3. **Execute** — the model calls tools (`read_file`, `write_file`,
   `apply_patch`, `run_command`, `run_tests`, `git_*`). Each call is screened,
   timed, streamed as an event and recorded.
4. **Observe** — every tool result is fed back as a `tool` message; errors are
   returned to the model as text, never swallowed.
5. **Verify** — the detected test suite actually runs. The verdict
   (PASSED/FAILED, exit code, duration) is recorded, or the report says that no
   suite exists.
6. **Report** — a final summary written from the transcript and the verification
   results. Runs that hit the step budget say so.

---

## 4. Security model

| Risk | Control |
| --- | --- |
| Agent writing outside the project | `PathGuard` resolves every path inside `DEVORA_WORKSPACE_ROOT`; absolute paths, `..` and symlink escapes are refused |
| Arbitrary commands | `CommandPolicy` allowlists executables, rejects shell operators and dangerous fragments; `CommandRunner` uses `create_subprocess_exec` (no shell) |
| Runaway processes | Per-command timeout, output caps, process-group kill |
| Secrets in logs or responses | `SecretFilter` redacts `sk-…` and bearer tokens; the API never returns the key |
| Unapproved sensitive actions | `run_command` and `git_commit` pause until you approve; tests and file edits do not ask |
| No audit trail | Every tool invocation is stored in `tool_invocations` with arguments, status, duration and summary |

---

## 5. API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Liveness + version |
| `POST` | `/api/projects` | Create a project + workspace directory |
| `GET` | `/api/projects` | List projects |
| `GET` | `/api/projects/{id}` | Read one project |
| `GET` | `/api/projects/{id}/index` | File tree + detected stack |
| `GET` | `/api/projects/{id}/files?path=` | Read a file |
| `PUT` | `/api/projects/{id}/files` | Save a file (editor) |
| `POST` | `/api/tasks` | Create a task from a natural-language goal |
| `GET` | `/api/tasks/{id}` | Task detail: plan, messages, tool calls |
| `POST` | `/api/tasks/{id}/run` | Run the agent loop, persist the outcome |
| `GET` | `/api/tasks/{id}/approvals` | Pending/decided approvals |
| `POST` | `/api/tasks/{id}/approvals/{approval_id}?approve=true` | Decide one |
| `WS` | `/ws/tasks/{id}` | Live agent events |

---

## 6. Testing

```bash
cd backend && python -m pytest -q      # 63 tests
cd frontend && npm run typecheck       # tsc --noEmit
cd frontend && npm run build           # production bundle
```

The suite covers path/command guards (including symlink escapes), the workspace
and coding engine, command timeouts and output caps, provider response parsing,
context trimming, tool dispatch, the full agent loop with a scripted provider
(success, step budget, blocked tool, provider error, real pytest verification)
and the HTTP API end to end.

---

## 7. Known limitations

- **One provider is implemented** (`openai_compatible`). Adding another means one
  factory function in `ai_core/registry.py`; nothing above that layer changes.
- **`POST /api/tasks/{id}/run` is synchronous** — it holds the request open for
  the whole run. A background worker + task queue is the next step.
- **SQLite** suits single-user desktop use; the SQLAlchemy layer is portable to
  Postgres when multi-user arrives.
- **Isolation needs Docker.** With `DEVORA_SANDBOX=none` there is none.
- **Monaco** is copied from `node_modules` into `public/monaco` at build time
  (14 MB of static assets) rather than bundled, which keeps the Vite build light
  and the desktop app offline-capable.
- **Tauri binaries are not built in CI here** — they need a Rust toolchain on the
  target OS.

## 8. Next milestones

1. Background task runner + cancellation, so runs survive a closed browser tab.
2. Repository ingestion from Git URLs, with branch/PR workflows.
3. Diff review UI (accept/reject individual edits) backed by `approvals`.
4. Retrieval over the codebase instead of a flat file listing in the prompt.
5. Per-project resource quotas and dependency installation.
6. Second provider (Anthropic-style messages API) to prove the abstraction.
