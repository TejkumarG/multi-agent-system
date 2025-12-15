FROM python:3.12-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv for fast package management
RUN pip install uv

# Copy all application code first (needed for editable install)
COPY . .

# Install dependencies (non-editable for production)
RUN uv pip install --system .

# Create data directory
RUN mkdir -p /app/data

# Default command (override in docker-compose)
CMD ["uvicorn", "apps.api_gateway.main:app", "--host", "0.0.0.0", "--port", "8000"]
