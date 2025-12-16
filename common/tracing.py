"""
Langfuse tracing for LLM calls.
Uses Langfuse Python SDK v3 with context managers.
"""
import os
from common.config import settings
from common.logging import get_logger

log = get_logger("tracing")

# Set environment variables for Langfuse (required for v3)
os.environ["LANGFUSE_PUBLIC_KEY"] = settings.langfuse_public_key or ""
os.environ["LANGFUSE_SECRET_KEY"] = settings.langfuse_secret_key or ""
os.environ["LANGFUSE_HOST"] = settings.langfuse_base_url or "https://cloud.langfuse.com"

# Initialize Langfuse client
langfuse = None

def init_langfuse():
    """Initialize Langfuse client if credentials are set."""
    global langfuse
    if settings.langfuse_secret_key and settings.langfuse_public_key:
        try:
            from langfuse import get_client
            langfuse = get_client()
            log.info("langfuse_initialized", host=settings.langfuse_base_url)
        except Exception as e:
            log.warning("langfuse_init_failed", error=str(e))
    else:
        log.info("langfuse_disabled", reason="No credentials")

def trace_llm_call(name: str, model: str, input_text: str, output_text: str,
                   metadata: dict = None, goal_id: str = None):
    """Trace an LLM call to Langfuse using v3 API."""
    if not langfuse:
        return

    try:
        # Use context manager for generations (Langfuse v3)
        with langfuse.start_as_current_observation(
            as_type="generation",
            name=name,
            model=model,
            input=input_text,
            metadata=metadata or {},
        ) as generation:
            generation.update(output=output_text)
        log.info("llm_call_traced", name=name, model=model, goal_id=goal_id)
    except Exception as e:
        log.warning("trace_failed", error=str(e))

def flush():
    """Flush pending traces."""
    if langfuse:
        try:
            langfuse.flush()
        except Exception as e:
            log.warning("flush_failed", error=str(e))

# Initialize on import
init_langfuse()
