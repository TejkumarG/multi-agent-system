"""
SQLite database for persisting goals, tasks, and results.
"""
import json
import aiosqlite
from datetime import datetime
from pathlib import Path

from common.logging import get_logger

log = get_logger("database")

DB_PATH = Path("data/mas.db")


async def init_db():
    """Initialize database tables."""
    DB_PATH.parent.mkdir(exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS goals (
                id TEXT PRIMARY KEY,
                description TEXT,
                status TEXT,
                created_at TEXT,
                completed_at TEXT,
                result TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                goal_id TEXT,
                action TEXT,
                params TEXT,
                status TEXT,
                result TEXT,
                created_at TEXT,
                FOREIGN KEY (goal_id) REFERENCES goals(id)
            )
        """)
        await db.commit()
        log.info("database_initialized", path=str(DB_PATH))


async def save_goal(goal_id: str, description: str, status: str = "processing"):
    """Save or update a goal."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR REPLACE INTO goals (id, description, status, created_at)
            VALUES (?, ?, ?, ?)
        """, (goal_id, description, status, datetime.utcnow().isoformat()))
        await db.commit()


async def update_goal(goal_id: str, status: str, result: dict = None):
    """Update goal status and result."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            UPDATE goals SET status = ?, completed_at = ?, result = ?
            WHERE id = ?
        """, (status, datetime.utcnow().isoformat(), json.dumps(result) if result else None, goal_id))
        await db.commit()


async def save_task(task_id: str, goal_id: str, action: str, params: dict, status: str):
    """Save a task."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR REPLACE INTO tasks (id, goal_id, action, params, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (task_id, goal_id, action, json.dumps(params), status, datetime.utcnow().isoformat()))
        await db.commit()


async def update_task(task_id: str, status: str, result: dict = None):
    """Update task status and result."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            UPDATE tasks SET status = ?, result = ? WHERE id = ?
        """, (status, json.dumps(result) if result else None, task_id))
        await db.commit()


async def get_all_goals():
    """Get all goals with summary."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT g.*, COUNT(t.id) as task_count
            FROM goals g LEFT JOIN tasks t ON g.id = t.goal_id
            GROUP BY g.id ORDER BY g.created_at DESC
        """) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_goal_detail(goal_id: str):
    """Get goal with all tasks."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("SELECT * FROM goals WHERE id = ?", (goal_id,)) as cursor:
            goal = await cursor.fetchone()
            if not goal:
                return None
            goal = dict(goal)

        async with db.execute(
            "SELECT * FROM tasks WHERE goal_id = ? ORDER BY created_at", (goal_id,)
        ) as cursor:
            tasks = [dict(row) for row in await cursor.fetchall()]

        # Parse JSON fields
        for task in tasks:
            task["params"] = json.loads(task["params"]) if task["params"] else {}
            task["result"] = json.loads(task["result"]) if task["result"] else None

        goal["result"] = json.loads(goal["result"]) if goal["result"] else None
        goal["tasks"] = tasks

        return goal
