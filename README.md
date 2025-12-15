# Multi-Agent System (MAS)

A production-ready multi-agent system with Hybrid RAG (Vector + Keyword + Graph), Human-in-the-Loop (HITL) approval, and observability.

## Features

- **Hybrid RAG**: Combines vector search (Qdrant), keyword search (BM25), and graph search (Neo4j)
- **Multi-Agent Architecture**: Planner, Executor, and Safety agents working together
- **Human-in-the-Loop (HITL)**: High-risk actions require human approval
- **Dynamic Tool Registry**: Extensible tool system with configurable risk scores
- **GraphRAG**: Entity extraction and relationship mapping for knowledge graphs
- **Observability**: Structured logging with Langfuse integration

## Architecture

```
                    +----------------+
                    |   Streamlit    |
                    |      UI        |
                    +-------+--------+
                            |
                    +-------v--------+
                    |  API Gateway   |
                    |   (FastAPI)    |
                    +-------+--------+
                            |
        +-------------------+-------------------+
        |                   |                   |
+-------v-------+   +-------v-------+   +-------v-------+
|    Planner    |   |   Executor    |   |    Safety     |
|    Agent      |   |    Agent      |   |    Agent      |
+---------------+   +-------+-------+   +---------------+
                            |
        +-------------------+-------------------+
        |                   |                   |
+-------v-------+   +-------v-------+   +-------v-------+
|    Qdrant     |   |    Neo4j      |   |   OpenAI      |
|   (Vector)    |   |   (Graph)     |   |   (LLM)       |
+---------------+   +---------------+   +---------------+
```

## Quick Start

### Prerequisites

- Docker and Docker Compose
- OpenAI API key

### 1. Clone and Configure

```bash
git clone <repository-url>
cd multi-agent-system
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```

### 2. Start with Docker

```bash
docker-compose up -d
```

### 3. Access Services

| Service | URL | Description |
|---------|-----|-------------|
| Streamlit UI | http://localhost:8501 | Web interface |
| FastAPI Docs | http://localhost:8000/docs | API documentation |
| Neo4j Browser | http://localhost:7474 | Graph database UI |
| Qdrant Dashboard | http://localhost:6333/dashboard | Vector DB UI |

## Local Development

### Setup

```bash
# Create virtual environment
uv venv

# Install dependencies
uv pip install -e ".[dev]"

# Start external services only
docker-compose up -d qdrant neo4j

# Run FastAPI locally
uv run uvicorn apps.api_gateway.main:app --reload --port 8000

# Run Streamlit locally (separate terminal)
uv run streamlit run ui.py
```

## API Endpoints

### Goals

```bash
# Submit a goal
curl -X POST http://localhost:8000/api/v1/goals \
  -H "Content-Type: application/json" \
  -d '{"description": "What is the vacation policy?"}'

# Get goal status
curl http://localhost:8000/api/v1/goals/{goal_id}

# List all goals
curl http://localhost:8000/api/v1/goals
```

### Human-in-the-Loop (HITL)

```bash
# Get pending approvals
curl http://localhost:8000/api/v1/hitl/pending

# Approve a task
curl -X POST http://localhost:8000/api/v1/hitl/{task_id}/approve \
  -H "Content-Type: application/json" \
  -d '{"approved": true}'

# Deny a task
curl -X POST http://localhost:8000/api/v1/hitl/{task_id}/approve \
  -H "Content-Type: application/json" \
  -d '{"approved": false}'
```

### Document Ingestion

```bash
# Ingest documents
curl -X POST http://localhost:8000/api/v1/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "documents": [{"text": "Document content here...", "id": "doc1"}],
    "extract_entities": true
  }'
```

### Search

```bash
# Hybrid search
curl -X POST "http://localhost:8000/api/v1/search?query=vacation+policy&top_k=5"
```

## Tool Registry

Tools are defined in `apps/executor/tools/__init__.py` with risk scores:

| Tool | Description | Risk Score |
|------|-------------|------------|
| `summarize` | Answer questions using RAG | 0.1 |
| `db.query` | Query database (read-only) | 0.1 |
| `db.delete` | Delete data from database | 0.9 |
| `shell.execute` | Execute shell commands | 1.0 |
| `github.push` | Push to git repository | 0.7 |
| `github.force_push` | Force push to git | 0.95 |

**Risk Thresholds:**
- Risk < 0.8: Auto-executed
- Risk >= 0.8: Requires HITL approval

## Project Structure

```
multi-agent-system/
├── apps/
│   ├── api_gateway/      # FastAPI routes and schemas
│   │   ├── main.py
│   │   └── routes/
│   ├── orchestrator/     # Planner agent, engine, state store
│   │   ├── planner_agent.py
│   │   ├── engine.py
│   │   └── state_store.py
│   ├── retrieval/        # Hybrid RAG (vector, keyword, graph)
│   │   ├── hybrid_retriever.py
│   │   ├── vector_retriever.py
│   │   ├── graph_retriever.py
│   │   └── entity_extractor.py
│   ├── executor/         # Executor agent and tools
│   │   ├── executor_agent.py
│   │   └── tools/
│   └── safety/           # Safety agent and risk rules
│       ├── safety_agent.py
│       └── risk_rules.py
├── common/               # Shared utilities
│   ├── config.py
│   ├── logging.py
│   └── models.py
├── tests/
├── ui.py                 # Streamlit UI
├── Dockerfile
├── docker-compose.yml
└── pyproject.toml
```

## Configuration

Environment variables (`.env`):

```env
# Required
OPENAI_API_KEY=sk-...

# Optional - Qdrant
QDRANT_HOST=localhost
QDRANT_PORT=6333

# Optional - Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password

# Optional - Langfuse (observability)
LANGFUSE_SECRET_KEY=sk-...
LANGFUSE_PUBLIC_KEY=pk-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

## Testing

```bash
# Run all tests
uv run pytest tests/

# Run specific test
uv run pytest tests/test_planner.py -v

# Run with coverage
uv run pytest tests/ --cov=apps

# Lint code
uv run ruff check .
```

## Usage Examples

### Scenario 1: Safe Question (Auto-executed)

```bash
curl -X POST http://localhost:8000/api/v1/goals \
  -H "Content-Type: application/json" \
  -d '{"description": "What is the company vacation policy?"}'
```

Response: Immediate answer using RAG (risk 0.1)

### Scenario 2: Risky Action (HITL Required)

```bash
curl -X POST http://localhost:8000/api/v1/goals \
  -H "Content-Type: application/json" \
  -d '{"description": "Execute cleanup script on server"}'
```

Response: Status `awaiting_approval` (risk 1.0)

Then approve via UI or API:
```bash
curl -X POST http://localhost:8000/api/v1/hitl/{task_id}/approve \
  -H "Content-Type: application/json" \
  -d '{"approved": true}'
```

## Docker Commands

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f api
docker-compose logs -f ui

# Rebuild after code changes
docker-compose build --no-cache
docker-compose up -d

# Stop all services
docker-compose down

# Stop and remove volumes
docker-compose down -v
```

## License

MIT
