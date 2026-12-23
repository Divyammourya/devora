"""Task endpoints: create, inspect, run the agent, handle approvals."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, status

from devora.api.deps import ContainerDep, SessionDep, project_or_404, task_or_404
from devora.db import repositories as repo
from devora.db.models import Approval, Message
from devora.schemas.task import (
    MessageRead,
    PlanStep,
    RunResult,
    TaskCreate,
    TaskDetail,
    TaskRead,
    ToolCallRead,
)

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def _plan_of(task) -> list[PlanStep]:
    if not task.plan:
        return []
    try:
        return [PlanStep(**item) for item in json.loads(task.plan)]
    except (json.JSONDecodeError, TypeError, ValueError):
        return []


def _to_detail(session, task) -> TaskDetail:
    messages = (
        session.query(Message)
        .filter(Message.task_id == task.id)
        .order_by(Message.id)
        .all()
    )
    calls = (
        session.query(repo.ToolInvocation)
        .filter(repo.ToolInvocation.task_id == task.id)
        .order_by(repo.ToolInvocation.id)
        .all()
    )
    return TaskDetail(
        id=task.id,
        project_id=task.project_id,
        goal=task.goal,
        status=task.status,
        plan=_plan_of(task),
        report=task.report,
        created_at=task.created_at,
        updated_at=task.updated_at,
        messages=[MessageRead.model_validate(m) for m in messages],
        tool_calls=[ToolCallRead.model_validate(c) for c in calls],
    )


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, session: SessionDep) -> TaskRead:
    project_or_404(session, payload.project_id)
    task = repo.create_task(session, payload.project_id, payload.goal)
    session.commit()
    return TaskRead(
        id=task.id,
        project_id=task.project_id,
        goal=task.goal,
        status=task.status,
        plan=[],
        report=None,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


@router.get("/{task_id}", response_model=TaskDetail)
def read_task(task_id: int, session: SessionDep) -> TaskDetail:
    return _to_detail(session, task_or_404(session, task_id))


@router.post("/{task_id}/run", response_model=RunResult)
async def run_task(
    task_id: int, session: SessionDep, container: ContainerDep
) -> RunResult:
    """Run the agent loop for a task and persist the outcome."""
    task = task_or_404(session, task_id)
    project = project_or_404(session, task.project_id)

    provider_error = container.check_provider()
    if provider_error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, provider_error)

    task.status = "running"
    session.commit()
    repo.add_message(session, task.id, "user", task.goal)
    session.commit()

    orchestrator = container.orchestrator(project.root_path)
    result = await orchestrator.run(task.id, task.goal)

    # Persist plan, report and the audit trail from the event stream.
    task.status = result.status.value
    task.plan = json.dumps([step.model_dump() for step in result.plan])
    task.report = result.report
    for event in result.events:
        if event.type == "tool_call":
            continue
        if event.type == "tool_result":
            repo.record_tool_call(
                session,
                task.id,
                tool_name=str(event.payload.get("tool", "")),
                arguments=json.dumps(event.payload.get("arguments", {})),
                status=str(event.payload.get("status", "ok")),
                summary=event.detail,
                duration_ms=int(event.payload.get("duration_ms", 0) or 0),
            )
        elif event.type == "message" and event.phase in {"execute", "report"}:
            repo.add_message(session, task.id, "assistant", event.detail)
    session.commit()
    return result


@router.get("/{task_id}/approvals")
def list_approvals(task_id: int, session: SessionDep) -> list[dict]:
    rows = session.query(Approval).filter(Approval.task_id == task_id).all()
    return [
        {
            "id": row.id,
            "action": row.action,
            "details": row.details,
            "status": row.status,
        }
        for row in rows
    ]


@router.post("/{task_id}/approvals/{approval_id}")
async def decide_approval(
    task_id: int, approval_id: int, approve: bool, container: ContainerDep
) -> dict:
    """Approve or reject the operation a run is waiting on."""
    resolve = getattr(container.approvals, "resolve", None)
    if resolve is None or not resolve(task_id, approval_id, approve):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No approval is waiting with that id")
    return {"id": approval_id, "status": "approved" if approve else "rejected"}
