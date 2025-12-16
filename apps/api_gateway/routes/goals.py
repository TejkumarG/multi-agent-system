"""
Goal submission and workflow management endpoints.
"""
import uuid
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel

from common.logging import get_logger
from common.models import Goal
from common import database as db
from common import tracing
from apps.orchestrator.engine import orchestrator

log = get_logger("goals")

router = APIRouter()


class GoalRequest(BaseModel):
    description: str
    metadata: dict = {}


class GoalResponse(BaseModel):
    goal_id: str
    status: str
    message: str


async def _process_goal_background(goal: Goal):
    """Background task to process goal."""
    await orchestrator.process_goal(goal)
    # Flush traces to Langfuse after goal completion
    tracing.flush()


@router.post("/goals", response_model=GoalResponse)
async def submit_goal(request: GoalRequest, background_tasks: BackgroundTasks):
    """Submit a new goal to the multi-agent system."""
    goal_id = f"goal_{uuid.uuid4().hex[:8]}"
    goal = Goal(id=goal_id, description=request.description, metadata=request.metadata)

    background_tasks.add_task(_process_goal_background, goal)

    log.info("goal_submitted", goal_id=goal_id, description=request.description[:50])
    return GoalResponse(goal_id=goal_id, status="processing", message="Goal submitted")


@router.post("/goals/sync")
async def submit_goal_sync(request: GoalRequest):
    """Submit and wait for goal completion (synchronous)."""
    goal_id = f"goal_{uuid.uuid4().hex[:8]}"
    goal = Goal(id=goal_id, description=request.description, metadata=request.metadata)

    result = await orchestrator.process_goal(goal)
    tracing.flush()  # Flush traces to Langfuse
    return {"goal_id": goal_id, **result}


@router.get("/goals/{goal_id}")
async def get_goal_status(goal_id: str):
    """Get goal with all tasks from SQLite."""
    goal = await db.get_goal_detail(goal_id)
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    return goal


@router.get("/goals")
async def list_goals():
    """List all goals from SQLite."""
    goals = await db.get_all_goals()
    return [
        {
            "goal_id": g["id"],
            "description": g["description"][:50] if g["description"] else "",
            "status": g["status"],
            "task_count": g["task_count"],
            "created_at": g["created_at"],
        }
        for g in goals
    ]
