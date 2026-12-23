# Devora AI — Architecture

## 1. Layers

```
┌─────────────────────────────────────────────────────────────┐
│  Frontend: React + TS + Tailwind + Monaco (Tauri 2 shell)   │
│  HTTP (REST) + WebSocket (agent events)                     │
└───────────────────────────┬─────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────┐
│  api/            routes, websocket, Container (wiring)       │
│  schemas/        Pydantic contracts                          │
├─────────────────────────────────────────────────────────────┤
│  agent_engine/   orchestrator · state · prompts · events     │
│                  approvals                                   │
├─────────────────────────────────────────────────────────────┤
│  ai_core/        LLMProvider · registry · context manager    │
│  tools/          ToolSpec + handlers                         │
├─────────────────────────────────────────────────────────────┤
│  project_intelligence/   indexer · analyzer                  │
│  coding_engine/          file ops · generator                │
│  execution_engine/       command runner                      │
│  testing_engine/         test discovery + run                │
│  version_control_engine/ git                                 │
│  workspace_engine/       workspace · tree                    │
│  security/               path guard · command policy         │
├─────────────────────────────────────────────────────────────┤
│  db/             SQLAlchemy models · repositories · sessions │
│  SQLite                                                      │
└─────────────────────────────────────────────────────────────┘
```

Dependencies point downward only. `ai_core` knows nothing about files; the
engines know nothing about HTTP; the API knows nothing about SQLAlchemy models
beyond the repositories.

## 2. Request lifecycle of one agent run

1. `POST /api/tasks` creates a `Task` row (`status=pending`).
2. `POST /api/tasks/{id}/run`:
   - resolves the project and its workspace root,
   - builds an `AgentOrchestrator` via `Container.orchestrator()` (fresh tool
     registry bound to that workspace),
   - `task.status = running` is committed before the loop starts.
3. The orchestrator runs the six phases. Every phase transition and tool call is
   published on the `EventBus`; the WebSocket endpoint forwards them.
4. Tool calls go through `ToolRegistry.invoke` → engine → guarded subprocess or
   filesystem access. Failures come back as `ERROR: …` text, not exceptions, so
   the model can react.
5. The result (status, plan, report) is written back to the task, and each
   `tool_result` event becomes a `tool_invocations` row (the audit trail).
6. The client fetches `GET /api/tasks/{id}` for the persisted view.

## 3. Data model

| Table | Holds |
| --- | --- |
| `projects` | name, slug, workspace root path |
| `tasks` | goal, status, plan (JSON), report |
| `messages` | user/assistant turns per task |
| `tool_invocations` | tool name, arguments, status, summary, duration |
| `approvals` | sensitive actions awaiting or holding a decision |

## 4. Interfaces that keep modules swappable

- `LLMProvider.complete(messages, tools, temperature) -> LLMResponse` — the only
  way anything talks to a model.
- `Tool` = `ToolSpec` + async handler + `requires_approval`. New capabilities are
  registered, never hardcoded into the loop.
- `ApprovalGate.request(task_id, tool, arguments) -> bool` — policy lives outside
  the orchestrator.
- `Workspace` — every file access goes through `PathGuard.resolve`.
- `CommandPolicy.check(command) -> argv` — the single place command rules live.

## 5. Why these choices

- **No shell**: `create_subprocess_exec` with an argv list means quoting and
  metacharacter bugs cannot become command injection.
- **Provider-neutral messages**: `Message` carries `tool_calls` and
  `tool_call_id`, so the transcript round-trips through any OpenAI-compatible
  API without leaking vendor types into the engines.
- **Events, not callbacks**: the orchestrator emits typed events; the WebSocket,
  the database and (later) a CLI can all consume the same stream.
- **Honest reporting**: verification is a real test run; when no suite exists the
  report says so, and hitting the step budget is stated explicitly.
