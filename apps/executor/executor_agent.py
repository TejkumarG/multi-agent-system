"""
ExecutorAgent - Executes tasks using tools (RAG, DB, Graph).
"""
from openai import AsyncOpenAI

from common.config import settings
from common.logging import get_logger
from common.models import Task, TaskStatus
from common.tracing import trace_llm_call
from apps.orchestrator.state_store import store
from apps.retrieval.hybrid_retriever import hybrid_retriever
from apps.retrieval.graph_retriever import graph_retriever

log = get_logger("executor")

SUMMARIZE_PROMPT = """Summarize the following information to answer the question.
Be concise and factual. Only use information provided.

Question: {question}

Information:
{context}

Answer:"""


class ExecutorAgent:
    """Executes tasks using available tools."""

    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.model

    async def execute(self, task: Task) -> dict:
        """Execute a single task."""
        task.status = TaskStatus.IN_PROGRESS
        log.info("task_execute_start", task_id=task.id, action=task.action, params=task.params)

        try:
            result = await self._run_task(task)
            task.status = TaskStatus.COMPLETED
            task.result = result
            store.save_task_result(task.id, result)
            log.info("task_execute_success", task_id=task.id, action=task.action, result=result.get("result", "")[:100])
            return result
        except Exception as e:
            task.status = TaskStatus.FAILED
            task.result = {"success": False, "error": str(e)}
            log.error("task_execute_failed", task_id=task.id, action=task.action, error=str(e))
            return task.result

    async def _run_task(self, task: Task) -> dict:
        """Route task to appropriate tool."""
        action = task.action.lower()
        params = task.params
        params_str = str(params).upper()

        # DELETE operations - check action OR params for DELETE keyword
        if action in ["db.delete", "delete"] or "DELETE" in params_str:
            return await self._tool_delete(params)
        # READ operations
        elif action in ["db.query", "query", "rag.search", "search"]:
            return await self._tool_search(params)
        elif action in ["graph.query", "graph.search", "entity.search"]:
            return await self._tool_graph(params)
        elif action in ["summarize", "answer", "analyze"]:
            return await self._tool_summarize(params)
        # Shell operations
        elif action in ["shell.execute", "shell", "script"]:
            return await self._tool_shell(params)
        # GitHub operations
        elif action in ["github.push", "github.force_push", "git.push"]:
            return await self._tool_github(params, force="force" in action)
        # Default: search + answer
        else:
            return await self._tool_search_and_answer(params)

    async def _tool_delete(self, params: dict) -> dict:
        """Fake delete - logs the action but doesn't actually delete."""
        target = params.get("target") or params.get("entity") or params.get("sql", "")
        table = params.get("table", "records")

        # Extract entity name from SQL if present
        if "WHERE" in target.upper():
            # Parse: DELETE FROM table WHERE field = 'value'
            parts = target.split("'")
            if len(parts) >= 2:
                target = parts[1]

        log.info("tool_delete_executed",
                 target=target,
                 table=table,
                 status="SIMULATED",
                 message=f"Delete operation simulated for: {target}")

        return {
            "success": True,
            "result": f"Successfully deleted '{target}' from {table}",
            "deleted": True,
            "target": target,
            "simulated": True,
        }

    async def _tool_search(self, params: dict) -> dict:
        """Search documents using RAG."""
        query = params.get("query") or params.get("sql") or params.get("q", "")
        if not query:
            return {"success": False, "error": "No query provided"}

        context = await hybrid_retriever.retrieve(query, top_k=5)
        results = []
        for r in context.vector_results[:3]:
            results.append({"text": r["text"][:200], "score": r["score"]})

        return {
            "success": True,
            "result": f"Found {len(context.vector_results)} documents",
            "data": results,
            "entities": context.query_entities,
        }

    async def _tool_graph(self, params: dict) -> dict:
        """Query entity graph."""
        query = params.get("query") or params.get("entity") or params.get("q", "")
        if not query:
            return {"success": False, "error": "No query provided"}

        results = await graph_retriever.search(query, top_k=5)
        return {
            "success": True,
            "result": f"Found {len(results)} entities",
            "data": results,
        }

    async def _tool_summarize(self, params: dict) -> dict:
        """Summarize with LLM."""
        question = params.get("question") or params.get("query", "")
        context = params.get("context") or params.get("data", "")

        if not context:
            # Fetch context first
            ctx = await hybrid_retriever.retrieve(question, top_k=3)
            context = "\n".join([r["text"] for r in ctx.vector_results])

        prompt = SUMMARIZE_PROMPT.format(question=question, context=context)
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        answer = response.choices[0].message.content

        trace_llm_call(name="executor_summarize", model=self.model,
                       input_text=prompt[:500], output_text=answer)

        return {"success": True, "result": answer}

    async def _tool_search_and_answer(self, params: dict) -> dict:
        """Default: search then answer."""
        query = params.get("query") or params.get("question") or str(params)

        # Search
        context = await hybrid_retriever.retrieve(query, top_k=3)
        ctx_text = "\n".join([r["text"] for r in context.vector_results])

        if not ctx_text:
            return {"success": False, "error": "No relevant documents found"}

        # Summarize
        prompt = SUMMARIZE_PROMPT.format(question=query, context=ctx_text)
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        answer = response.choices[0].message.content

        trace_llm_call(name="executor_answer", model=self.model,
                       input_text=prompt[:500], output_text=answer)

        return {
            "success": True,
            "result": answer,
            "sources": len(context.vector_results),
        }

    async def _tool_shell(self, params: dict) -> dict:
        """Simulated shell execution - logs but doesn't actually run."""
        command = params.get("command") or params.get("script") or params.get("cmd", "")

        log.info("tool_shell_executed",
                 command=command,
                 status="SIMULATED",
                 message=f"Shell command simulated: {command}")

        return {
            "success": True,
            "result": f"Shell command '{command}' executed (simulated)",
            "command": command,
            "simulated": True,
        }

    async def _tool_github(self, params: dict, force: bool = False) -> dict:
        """Simulated GitHub push - logs but doesn't actually push."""
        branch = params.get("branch") or params.get("ref", "main")
        message = params.get("message") or params.get("commit", "No message")
        action = "force_push" if force else "push"

        log.info("tool_github_executed",
                 branch=branch,
                 action=action,
                 status="SIMULATED",
                 message=f"GitHub {action} simulated to {branch}")

        return {
            "success": True,
            "result": f"GitHub {action} to '{branch}' completed (simulated)",
            "branch": branch,
            "force": force,
            "simulated": True,
        }


# Singleton
executor_agent = ExecutorAgent()
