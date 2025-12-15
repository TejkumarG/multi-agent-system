"""
Tool Registry - Dynamic tool discovery for planner and executor.
No hardcoding - tools are registered here and discovered dynamically.
"""
from dataclasses import dataclass
from typing import Callable, Optional


@dataclass
class Tool:
    """Tool definition with metadata for planner and safety."""
    name: str
    description: str
    risk_score: float  # 0.0 = safe, 1.0 = dangerous
    example: str  # Example usage for planner
    params: list[str]  # Required parameters


# Tool Registry - Add new tools here
TOOLS: dict[str, Tool] = {
    "summarize": Tool(
        name="summarize",
        description="Answer questions using retrieved context",
        risk_score=0.1,
        example='{"action": "summarize", "params": {"question": "What is X?"}}',
        params=["question"],
    ),
    "db.query": Tool(
        name="db.query",
        description="Search/read data from database or documents",
        risk_score=0.2,
        example='{"action": "db.query", "params": {"query": "search term"}}',
        params=["query"],
    ),
    "db.delete": Tool(
        name="db.delete",
        description="Delete data from database (requires approval)",
        risk_score=0.9,
        example='{"action": "db.delete", "params": {"target": "record to delete"}}',
        params=["target"],
    ),
    "graph.query": Tool(
        name="graph.query",
        description="Query entity relationships in knowledge graph",
        risk_score=0.2,
        example='{"action": "graph.query", "params": {"entity": "Person or Concept"}}',
        params=["entity"],
    ),
    "shell.execute": Tool(
        name="shell.execute",
        description="Execute shell commands or scripts (requires approval)",
        risk_score=1.0,
        example='{"action": "shell.execute", "params": {"command": "script.sh"}}',
        params=["command"],
    ),
    "github.push": Tool(
        name="github.push",
        description="Push changes to git repository",
        risk_score=0.7,
        example='{"action": "github.push", "params": {"branch": "main", "message": "commit msg"}}',
        params=["branch"],
    ),
    "github.force_push": Tool(
        name="github.force_push",
        description="Force push to git repository (requires approval)",
        risk_score=0.95,
        example='{"action": "github.force_push", "params": {"branch": "main"}}',
        params=["branch"],
    ),
}


def get_tool(name: str) -> Optional[Tool]:
    """Get tool by name."""
    return TOOLS.get(name.lower())


def get_risk_score(action: str) -> float:
    """Get risk score for an action."""
    tool = get_tool(action)
    return tool.risk_score if tool else 0.5  # Default medium risk for unknown


def get_tools_prompt() -> str:
    """Generate dynamic prompt section for planner with all available tools."""
    lines = ["Available actions:"]
    for name, tool in TOOLS.items():
        lines.append(f"- {name}: {tool.description} (risk: {tool.risk_score})")
    lines.append("")
    lines.append("Examples:")
    for name, tool in TOOLS.items():
        lines.append(f"{tool.description} → {tool.example}")
    return "\n".join(lines)


def list_tools() -> list[dict]:
    """List all tools for API."""
    return [
        {
            "name": t.name,
            "description": t.description,
            "risk_score": t.risk_score,
            "params": t.params,
        }
        for t in TOOLS.values()
    ]
