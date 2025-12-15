"""
Shared Pydantic models used across all services.
"""
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    AWAITING_APPROVAL = "awaiting_approval"
    AWAITING_INPUT = "awaiting_input"  # Human input needed


class Goal(BaseModel):
    """User goal submitted to the system."""
    id: str
    description: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class Task(BaseModel):
    """Single task in a workflow."""
    id: str
    goal_id: str
    action: str
    params: dict[str, Any] = Field(default_factory=dict)
    status: TaskStatus = TaskStatus.PENDING
    result: Any = None
    risk_score: float = 0.0


class TaskGraph(BaseModel):
    """Ordered list of tasks for a goal."""
    goal_id: str
    tasks: list[Task]
    ctx_hash: str


class ContextBundle(BaseModel):
    """Retrieved context from hybrid RAG."""
    query: str
    query_entities: list[str] = Field(default_factory=list)  # Key elements from query
    vector_results: list[dict] = Field(default_factory=list)
    keyword_results: list[dict] = Field(default_factory=list)
    graph_results: list[dict] = Field(default_factory=list)
    confidence: float = 0.0

    def hash(self) -> str:
        """Generate hash for context deduplication."""
        import hashlib
        content = f"{self.vector_results}{self.keyword_results}{self.graph_results}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]


class HITLAction(BaseModel):
    """Human-in-the-loop approval request."""
    task_id: str
    action: str
    risk_score: float
    approved: bool | None = None
    reason: str = ""


class HumanInput(BaseModel):
    """Request for human input during execution."""
    task_id: str
    question: str
    options: list[str] = []  # Empty = free text input
    response: str | None = None
