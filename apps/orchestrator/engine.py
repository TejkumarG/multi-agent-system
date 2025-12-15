"""
Orchestrator Engine - Coordinates agents for goal execution.
Flow: Goal → Retrieve Context → Plan → Safety Check → Execute
"""
from common.logging import get_logger
from common.models import Goal, Task, TaskStatus, HITLAction, HumanInput
from common import database as db
from apps.orchestrator.state_store import store
from apps.orchestrator.planner_agent import planner_agent
from apps.executor.executor_agent import executor_agent
from apps.safety.safety_agent import safety_agent
from apps.retrieval.hybrid_retriever import hybrid_retriever

log = get_logger("orchestrator")

# Pending HITL approvals and human inputs
pending_hitl: dict[str, HITLAction] = {}
pending_inputs: dict[str, HumanInput] = {}


class Orchestrator:
    """Main orchestration engine for the multi-agent system."""

    async def process_goal(self, goal: Goal) -> dict:
        """
        Process a goal through the full pipeline.
        Returns clean summary with final answer.
        """
        store.save_goal(goal)
        await db.save_goal(goal.id, goal.description, "processing")
        log.info("goal_processing_start", goal_id=goal.id, description=goal.description)

        # Step 1: Retrieve context
        context = await hybrid_retriever.retrieve(goal.description)
        log.info("step1_context_retrieved",
                 goal_id=goal.id,
                 confidence=context.confidence,
                 vector_count=len(context.vector_results),
                 graph_count=len(context.graph_results))

        # Step 2: Plan tasks
        task_graph = await planner_agent.plan(goal, context)
        if not task_graph.tasks:
            log.error("step2_planning_failed", goal_id=goal.id, error="No tasks generated")
            await db.update_goal(goal.id, "failed", {"error": "No tasks generated"})
            return {"status": "failed", "error": "No tasks generated"}

        log.info("step2_plan_created",
                 goal_id=goal.id,
                 task_count=len(task_graph.tasks),
                 tasks=[t.action for t in task_graph.tasks])

        # Save tasks to DB
        for task in task_graph.tasks:
            await db.save_task(task.id, goal.id, task.action, task.params, "pending")

        # Step 3: Execute tasks with safety checks
        steps = []
        final_answer = None
        for task in task_graph.tasks:
            await db.update_task(task.id, "in_progress")
            result = await self._execute_with_safety(task)
            await db.update_task(task.id, result.get("status", "completed"), result)

            steps.append({
                "action": task.action,
                "status": "success" if result.get("success") else "failed",
                "summary": result.get("result", "")[:200] if result.get("result") else None,
            })

            # Keep best answer (skip generic "Found X documents" responses)
            if result.get("success") and result.get("result"):
                answer_text = result.get("result", "")
                if not answer_text.startswith("Found ") and len(answer_text) > 50:
                    final_answer = answer_text

            if result.get("status") == "awaiting_approval":
                await db.update_goal(goal.id, "awaiting_approval")
                return {"status": "awaiting_approval", "task_id": task.id, "steps": steps}

            if not result.get("success", False):
                await db.update_goal(goal.id, "failed", {"steps": steps, "error": result.get("error")})
                return {"status": "failed", "error": result.get("error"), "steps": steps}

        # Build clean response
        response = {
            "status": "completed",
            "goal_id": goal.id,
            "answer": final_answer,
            "steps": steps,
            "task_count": len(steps),
        }
        await db.update_goal(goal.id, "completed", response)
        log.info("goal_completed", goal_id=goal.id, tasks=len(steps))
        return response

    async def _execute_with_safety(self, task: Task) -> dict:
        """Execute task with safety check."""
        # Safety check
        decision, risk_score, hitl_action = safety_agent.check(task)

        if decision == "require_hitl":
            task.status = TaskStatus.AWAITING_APPROVAL
            pending_hitl[task.id] = hitl_action
            log.info("hitl_required", task_id=task.id, risk_score=risk_score)
            return {"status": "awaiting_approval", "risk_score": risk_score}

        # Execute
        result = await executor_agent.execute(task)
        return {"status": "executed", "success": result.get("success"), **result}

    async def approve_task(self, task_id: str, approved: bool) -> dict:
        """Handle HITL approval and continue execution."""
        if task_id not in pending_hitl:
            return {"error": "No pending approval for this task"}

        hitl_action = pending_hitl.pop(task_id)
        hitl_action.approved = approved

        # Extract goal_id from task_id (format: goal_xxx_task_n)
        goal_id = "_".join(task_id.split("_")[:2])

        if not approved:
            log.info("task_rejected", task_id=task_id)
            await db.update_task(task_id, "rejected", {"rejected": True})
            await db.update_goal(goal_id, "rejected", {"reason": "User rejected high-risk task"})
            return {"status": "rejected", "task_id": task_id}

        # Find and execute the task
        for gid, plan_data in store._plans.items():
            task_graph = plan_data["graph"]
            for i, task in enumerate(task_graph.tasks):
                if task.id == task_id:
                    # Execute approved task
                    result = await executor_agent.execute(task)
                    await db.update_task(task_id, "completed", result)
                    log.info("task_approved_executed", task_id=task_id)

                    # Execute remaining tasks
                    final_answer = result.get("result")
                    steps = [{"action": task.action, "status": "success", "summary": str(final_answer)[:200]}]

                    for remaining in task_graph.tasks[i + 1:]:
                        await db.update_task(remaining.id, "in_progress")
                        res = await self._execute_with_safety(remaining)
                        await db.update_task(remaining.id, res.get("status", "completed"), res)
                        steps.append({"action": remaining.action, "status": res.get("status")})
                        if res.get("result") and len(str(res.get("result"))) > 50:
                            final_answer = res.get("result")

                    # Mark goal completed
                    response = {"status": "completed", "answer": final_answer, "steps": steps}
                    await db.update_goal(goal_id, "completed", response)
                    return {"status": "executed", "answer": final_answer, **result}

        return {"error": "Task not found"}

    def get_pending_approvals(self) -> list[HITLAction]:
        """Get all pending HITL approvals."""
        return list(pending_hitl.values())

    def request_human_input(self, task_id: str, question: str, options: list[str] = None) -> HumanInput:
        """Request input from human during execution."""
        human_input = HumanInput(
            task_id=task_id,
            question=question,
            options=options or [],
        )
        pending_inputs[task_id] = human_input
        log.info("human_input_requested", task_id=task_id, question=question[:50])
        return human_input

    async def provide_human_input(self, task_id: str, response: str) -> dict:
        """Provide human input and continue execution."""
        if task_id not in pending_inputs:
            return {"error": "No pending input request for this task"}

        human_input = pending_inputs.pop(task_id)
        human_input.response = response
        log.info("human_input_received", task_id=task_id, response=response[:50])

        # Find and continue the task with human input
        for goal_id, plan_data in store._plans.items():
            task_graph = plan_data["graph"]
            for task in task_graph.tasks:
                if task.id == task_id:
                    task.params["human_input"] = response
                    result = await executor_agent.execute(task)
                    return {"status": "continued", "task_id": task_id, **result}

        return {"error": "Task not found"}

    def get_pending_inputs(self) -> list[HumanInput]:
        """Get all pending human input requests."""
        return list(pending_inputs.values())


# Singleton
orchestrator = Orchestrator()
