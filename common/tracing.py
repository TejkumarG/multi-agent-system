"""
Langfuse tracing for LLM calls.
"""
from common.config import settings
from common.logging import get_logger

log = get_logger("tracing")

# Initialize Langfuse client
langfuse = None

def init_langfuse():
    """Initialize Langfuse client if credentials are set."""
    global langfuse
    if settings.langfuse_secret_key and settings.langfuse_public_key:
        try:
            from langfuse import Langfuse
            langfuse = Langfuse(
                public_key=settings.langfuse_public_key,
                secret_key=settings.langfuse_secret_key,
                host=settings.langfuse_base_url,
            )
            log.info("langfuse_initialized", host=settings.langfuse_base_url)
        except Exception as e:
            log.warning("langfuse_init_failed", error=str(e))
    else:
        log.info("langfuse_disabled", reason="No credentials")

def trace_llm_call(name: str, model: str, input_text: str, output_text: str,
                   metadata: dict = None, goal_id: str = None):
    """Trace an LLM call to Langfuse."""
    if not langfuse:
        return

    try:
        trace = langfuse.trace(
            name=name,
            metadata=metadata or {},
            session_id=goal_id,
        )
        trace.generation(
            name=f"{name}_generation",
            model=model,
            input=input_text,
            output=output_text,
            metadata=metadata,
        )
        log.info("llm_call_traced", name=name, model=model, goal_id=goal_id)
    except Exception as e:
        log.warning("trace_failed", error=str(e))

def flush():
    """Flush pending traces."""
    if langfuse:
        langfuse.flush()

# Initialize on import
init_langfuse()
