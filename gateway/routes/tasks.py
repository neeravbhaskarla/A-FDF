"""Task routes: submit, list, get, cancel, resume, pr info."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from gateway.models import (
    PRInfoResponse,
    ResumeRequest,
    TaskCreateRequest,
    TaskCreateResponse,
    TaskListEntry,
    TaskListResponse,
    TaskStatusResponse,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post(
    "",
    response_model=TaskCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit a new task",
)
def create_task(body: TaskCreateRequest, request: Request) -> TaskCreateResponse:
    runner = request.app.state.runner
    store = request.app.state.store
    if body.delivery.mode == "local_folder" and not body.delivery.destination:
        raise HTTPException(
            status_code=422,
            detail="delivery.mode='local_folder' requires delivery.destination",
        )
    # Inject delivery config into metadata so the review agent picks it up.
    merged_metadata = {**body.metadata, "delivery": body.delivery.model_dump()}
    record = store.create(
        description=body.description,
        blueprint=body.blueprint,
        repo_path=body.repo_path,
        branch=body.branch,
        metadata=merged_metadata,
    )
    store.update(record.task_id, delivery_mode=body.delivery.mode)
    runner.launch(record.task_id)
    return TaskCreateResponse(
        task_id=record.task_id,
        blueprint=record.blueprint,
        created_at=record.created_at,
        events_url=f"/tasks/{record.task_id}/events",
    )


@router.get("", response_model=TaskListResponse, summary="List tasks")
def list_tasks(request: Request, status_filter: str | None = None) -> TaskListResponse:
    store = request.app.state.store
    records = store.list(status=status_filter if status_filter else None)
    return TaskListResponse(
        tasks=[
            TaskListEntry(
                task_id=r.task_id,
                status=r.status,
                blueprint=r.blueprint,
                created_at=r.created_at,
            )
            for r in records
        ]
    )


@router.get("/{task_id}", response_model=TaskStatusResponse, summary="Get task status")
def get_task(task_id: str, request: Request) -> TaskStatusResponse:
    store = request.app.state.store
    runner = request.app.state.runner
    rec = store.get(task_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    usage = runner.token_counter().get(task_id)
    return TaskStatusResponse(
        task_id=rec.task_id,
        status=rec.status,
        blueprint=rec.blueprint,
        current_node=rec.current_node,
        events_count=len(rec.events),
        started_at=rec.started_at,
        completed_at=rec.completed_at,
        pr_url=rec.pr_url,
        delivery_mode=rec.delivery_mode,  # type: ignore[arg-type]
        local_delivery_path=rec.local_delivery_path,
        escalation_reason=rec.escalation_reason,
        token_usage=usage.to_dict(),
    )


@router.delete("/{task_id}", summary="Cancel a task")
def cancel_task(task_id: str, request: Request) -> dict[str, str]:
    store = request.app.state.store
    rec = store.get(task_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    if rec.status in ("completed", "failed", "escalated", "cancelled"):
        return {"task_id": task_id, "status": rec.status}
    store.update(task_id, status="cancelled")
    return {"task_id": task_id, "status": "cancelled"}


@router.post("/{task_id}/resume", summary="Resume an escalated task after human review")
def resume_task(task_id: str, body: ResumeRequest, request: Request) -> dict[str, str]:
    store = request.app.state.store
    rec = store.get(task_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    if rec.status != "escalated":
        raise HTTPException(
            status_code=409, detail=f"Task is {rec.status!r}; only escalated tasks can be resumed"
        )
    store.update(task_id, status="running", escalation_reason=None)
    request.app.state.runner.launch(task_id)
    return {"task_id": task_id, "status": "running", "note": body.note or ""}


@router.get("/{task_id}/pr", response_model=PRInfoResponse, summary="Get PR info if created")
def get_pr(task_id: str, request: Request) -> PRInfoResponse:
    rec = request.app.state.store.get(task_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return PRInfoResponse(
        task_id=task_id,
        pr_url=rec.pr_url,
        branch=rec.pr_branch,
        draft=rec.pr_draft,
    )
