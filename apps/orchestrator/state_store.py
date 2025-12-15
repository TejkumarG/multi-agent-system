"""
StateStore - In-memory state management for workflows.
Simple Python dict, no Redis needed.
"""
from typing import Any
from common.logging import get_logger
from common.models import TaskGraph, Goal

log = get_logger("state_store")


class StateStore:
    """In-memory state store for workflow management."""

    def __init__(self):
        self._plans: dict[str, dict] = {}
        self._goals: dict[str, Goal] = {}
        self._task_results: dict[str, Any] = {}

    def save_goal(self, goal: Goal) -> None:
        self._goals[goal.id] = goal
        log.info("goal_saved", goal_id=goal.id)

    def get_goal(self, goal_id: str) -> Goal | None:
        return self._goals.get(goal_id)

    def list_goals(self) -> list[Goal]:
        return list(self._goals.values())

    def save_plan(self, goal_id: str, task_graph: TaskGraph, ctx_hash: str) -> None:
        self._plans[goal_id] = {"graph": task_graph, "ctx_hash": ctx_hash}
        log.info("plan_saved", goal_id=goal_id, ctx_hash=ctx_hash, task_count=len(task_graph.tasks))

    def get_last_plan(self, goal_id: str) -> dict | None:
        return self._plans.get(goal_id)

    def save_task_result(self, task_id: str, result: Any) -> None:
        self._task_results[task_id] = result
        log.info("task_result_saved", task_id=task_id)

    def get_task_result(self, task_id: str) -> Any:
        return self._task_results.get(task_id)


# Singleton instance
store = StateStore()
