import { useMemo, useState } from "react";

import { api } from "../api";
import type { AgentEvent, PlanStep, TaskDetail } from "../types";

interface Props {
  projectId: number | null;
  task: TaskDetail | null;
  events: AgentEvent[];
  connected: boolean;
  running: boolean;
  error: string | null;
  report: string | null;
  onRun: (goal: string) => void;
}

const PHASE_ORDER = ["understand", "plan", "execute", "observe", "verify", "report"];

function phaseBadgeClass(phase: string): string {
  const index = PHASE_ORDER.indexOf(phase);
  return index >= 0 ? "text-accent-400" : "text-slate-400";
}

export default function AgentPanel({
  projectId,
  task,
  events,
  connected,
  running,
  error,
  report,
  onRun,
}: Props) {
  const [goal, setGoal] = useState("");
  const plan: PlanStep[] = useMemo(() => {
    const planned = events.find((event) => Array.isArray(event.payload.plan));
    if (planned) return planned.payload.plan as PlanStep[];
    return task?.plan ?? [];
  }, [events, task]);

  // A request is pending until the run reports the result of that tool call.
  const pending = useMemo(() => {
    let waiting: AgentEvent | null = null;
    for (const event of events) {
      if (event.type === "approval_required") waiting = event;
      else if (event.type === "tool_result" || event.type === "done") waiting = null;
    }
    return waiting;
  }, [events]);
  const [decisionError, setDecisionError] = useState<string | null>(null);

  const decide = async (approve: boolean) => {
    if (!pending) return;
    setDecisionError(null);
    try {
      await api.decideApproval(pending.task_id, pending.payload.approval_id as number, approve);
    } catch (cause) {
      setDecisionError(cause instanceof Error ? cause.message : "Could not send decision");
    }
  };

  const currentPhase = events.length > 0 ? events[events.length - 1].phase : "idle";

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-ink-700 p-3">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-100">Agent</h2>
          <span className="font-mono text-[10px] uppercase tracking-wide text-slate-500">
            {running ? "running" : (task?.status ?? currentPhase)}
            {connected && <span className="ml-2 text-accent-500">● live</span>}
          </span>
        </div>
        <textarea
          value={goal}
          onChange={(event) => setGoal(event.target.value)}
          placeholder="Describe the task, e.g. add a /health endpoint with a test"
          rows={3}
          className="w-full resize-none rounded border border-ink-600 bg-ink-900 p-2 text-xs text-slate-200 outline-none focus:border-accent-600"
        />
        <button
          type="button"
          disabled={running || goal.trim().length === 0 || projectId === null}
          onClick={() => onRun(goal.trim())}
          className="mt-2 w-full rounded bg-accent-600 px-3 py-1.5 text-xs font-semibold text-ink-900 disabled:opacity-40"
        >
          {running ? "Working…" : "Run agent"}
        </button>
        {error && (
          <p className="mt-2 rounded border border-red-900 bg-red-950/40 p-2 text-[11px] text-red-300">
            {error}
          </p>
        )}
      </div>

      {running && pending && (
        <div className="border-b border-ink-700 bg-ink-800 p-3">
          <h3 className="mb-1 text-[11px] uppercase tracking-wide text-accent-400">
            Approval needed: {String(pending.payload.tool)}
          </h3>
          <pre className="mb-2 max-h-32 overflow-auto whitespace-pre-wrap font-mono text-[11px] text-slate-200">
            {JSON.stringify(pending.payload.arguments, null, 2)}
          </pre>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => void decide(true)}
              className="rounded bg-accent-600 px-3 py-1 text-xs font-semibold text-ink-900"
            >
              Approve
            </button>
            <button
              type="button"
              onClick={() => void decide(false)}
              className="rounded border border-ink-600 px-3 py-1 text-xs text-slate-300"
            >
              Reject
            </button>
          </div>
          {decisionError && <p className="mt-1 text-[11px] text-red-300">{decisionError}</p>}
        </div>
      )}

      {plan.length > 0 && (
        <div className="border-b border-ink-700 p-3">
          <h3 className="mb-1 text-[11px] uppercase tracking-wide text-slate-500">Plan</h3>
          <ol className="space-y-1">
            {plan.map((step) => (
              <li key={step.id} className="text-xs text-slate-300">
                <span className="mr-1 font-mono text-slate-500">{step.id}.</span>
                {step.title}
                {step.detail && (
                  <p className="ml-4 text-[11px] text-slate-500">{step.detail}</p>
                )}
              </li>
            ))}
          </ol>
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        <h3 className="mb-1 text-[11px] uppercase tracking-wide text-slate-500">Activity</h3>
        <div className="space-y-1.5">
          {events.length === 0 && (
            <p className="text-xs text-slate-500">No activity yet.</p>
          )}
          {events.map((event, index) => (
            <div key={`${event.type}-${index}`} className="text-xs">
              <span className={`mr-1 font-mono text-[10px] uppercase ${phaseBadgeClass(event.phase)}`}>
                {event.phase}
              </span>
              <span
                className={
                  event.type === "error"
                    ? "text-red-300"
                    : event.type === "tool_call"
                      ? "font-mono text-[11px] text-sky-300"
                      : "text-slate-300"
                }
              >
                {event.detail}
              </span>
            </div>
          ))}
        </div>
        {report && (
          <div className="mt-3 rounded border border-ink-600 bg-ink-800 p-2">
            <h3 className="mb-1 text-[11px] uppercase tracking-wide text-slate-500">Report</h3>
            <pre className="whitespace-pre-wrap font-sans text-[11px] text-slate-300">{report}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
