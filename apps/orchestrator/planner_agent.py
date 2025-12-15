"""
PlannerAgent - Converts goal + context into TaskGraph.
"""
import json
from openai import AsyncOpenAI

from common.config import settings
from common.logging import get_logger
from common.models import Goal, Task, TaskGraph, ContextBundle, TaskStatus
from common.tracing import trace_llm_call
from apps.orchestrator.state_store import store
from apps.executor.tools import get_tools_prompt

log = get_logger("planner")


def build_planner_prompt() -> str:
    """Build planner prompt dynamically from tool registry."""
    tools_section = get_tools_prompt()
    return f"""You are a task planner. Create MINIMAL tasks to achieve the goal.

{tools_section}

RULES:
1. Use ONLY 1-2 tasks maximum
2. For questions: use ONE "summarize" task
3. For deletions: use ONE "db.delete" task
4. For shell/script operations: use "shell.execute"
5. For git operations: use "github.push" or "github.force_push"
6. NEVER create redundant tasks
7. Always choose the most appropriate action from available tools

Return ONLY a JSON array, nothing else."""


class PlannerAgent:
    """Converts goals into executable task graphs."""

    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.model

    async def plan(self, goal: Goal, context: ContextBundle) -> TaskGraph:
        """
        Produce a deterministic task list.
        Skips replanning if context hash unchanged.
        """
        ctx_hash = context.hash()
        previous = store.get_last_plan(goal.id)

        if previous and previous["ctx_hash"] == ctx_hash:
            log.info("plan_cache_hit", goal_id=goal.id, ctx_hash=ctx_hash)
            return previous["graph"]

        prompt = self._build_prompt(goal, context)
        system_prompt = build_planner_prompt()
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            temperature=0,
        )

        content = response.choices[0].message.content

        # Trace LLM call to Langfuse
        trace_llm_call(
            name="planner",
            model=self.model,
            input_text=prompt,
            output_text=content,
            goal_id=goal.id,
            metadata={"ctx_hash": ctx_hash}
        )

        tasks = self._parse_tasks(goal.id, content)
        task_graph = TaskGraph(goal_id=goal.id, tasks=tasks, ctx_hash=ctx_hash)

        store.save_plan(goal.id, task_graph, ctx_hash)
        log.info("plan_created", goal_id=goal.id, task_count=len(tasks), ctx_hash=ctx_hash)

        return task_graph

    def _build_prompt(self, goal: Goal, context: ContextBundle) -> str:
        ctx_str = ""
        if context.query_entities:
            ctx_str += f"Key entities: {', '.join(context.query_entities)}\n"
        if context.vector_results:
            ctx_str += f"Relevant docs: {json.dumps([r['text'][:100] for r in context.vector_results[:3]])}\n"
        if context.graph_results:
            ctx_str += f"Entity relations: {json.dumps(context.graph_results[:3])}\n"

        return f"Goal: {goal.description}\n\nContext:\n{ctx_str or 'No context available'}"

    def _parse_tasks(self, goal_id: str, content: str) -> list[Task]:
        """Parse LLM response into Task objects."""
        try:
            # Clean markdown code blocks if present
            content = content.strip()
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]

            task_data = json.loads(content)
            tasks = []
            for i, t in enumerate(task_data):
                task = Task(
                    id=f"{goal_id}_task_{i}",
                    goal_id=goal_id,
                    action=t.get("action", "unknown"),
                    params=t.get("params", {}),
                    status=TaskStatus.PENDING,
                )
                tasks.append(task)
            return tasks
        except json.JSONDecodeError as e:
            log.error("plan_parse_error", error=str(e), content=content[:200])
            return []


# Singleton
planner_agent = PlannerAgent()
