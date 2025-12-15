"""
Human-in-the-loop endpoints: approvals and human input.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from common.logging import get_logger
from apps.orchestrator.engine import orchestrator

log = get_logger("hitl")

router = APIRouter()


class ApprovalRequest(BaseModel):
    approved: bool
    reason: str = ""


class HumanInputRequest(BaseModel):
    response: str


@router.get("/hitl/pending")
async def list_pending_approvals():
    """List all actions awaiting human approval."""
    pending = orchestrator.get_pending_approvals()
    return [
        {
            "task_id": p.task_id,
            "action": p.action,
            "risk_score": p.risk_score,
        }
        for p in pending
    ]


@router.post("/hitl/{task_id}/approve")
async def approve_action(task_id: str, request: ApprovalRequest):
    """Approve or deny a pending action."""
    result = await orchestrator.approve_task(task_id, request.approved)

    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])

    log.info("hitl_decision", task_id=task_id, approved=request.approved)
    return result


@router.get("/hitl/inputs")
async def list_pending_inputs():
    """List all tasks awaiting human input."""
    pending = orchestrator.get_pending_inputs()
    return [
        {
            "task_id": p.task_id,
            "question": p.question,
            "options": p.options,
        }
        for p in pending
    ]


@router.post("/hitl/{task_id}/input")
async def provide_input(task_id: str, request: HumanInputRequest):
    """Provide human input for a pending task."""
    result = await orchestrator.provide_human_input(task_id, request.response)

    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])

    log.info("human_input_provided", task_id=task_id)
    return result
