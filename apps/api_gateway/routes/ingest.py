"""
Document ingestion endpoints for RAG.
"""
import uuid
from fastapi import APIRouter
from pydantic import BaseModel

from common.logging import get_logger
from apps.retrieval.hybrid_retriever import hybrid_retriever
from apps.retrieval.entity_extractor import entity_extractor

log = get_logger("ingest")

router = APIRouter()

CHUNK_SIZE = 500  # characters per chunk
CHUNK_OVERLAP = 50  # overlap between chunks


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split text into overlapping chunks by fixed size."""
    if len(text) <= chunk_size:
        return [text]

    chunks = []
    start = 0
    step = chunk_size - overlap

    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]

        # Try to break at sentence or paragraph boundary
        if end < len(text):
            # Look for paragraph break
            para_break = chunk.rfind('\n\n')
            if para_break > chunk_size // 2:
                chunk = chunk[:para_break]
                end = start + para_break
            else:
                # Look for sentence break
                for sep in ['. ', '.\n', '! ', '? ']:
                    sent_break = chunk.rfind(sep)
                    if sent_break > chunk_size // 2:
                        chunk = chunk[:sent_break + 1]
                        end = start + sent_break + 1
                        break

        chunks.append(chunk.strip())
        start = end if end > start else start + step

    return chunks


class Document(BaseModel):
    id: str | None = None
    text: str
    metadata: dict = {}


class IngestRequest(BaseModel):
    documents: list[Document]
    extract_entities: bool = True


@router.post("/ingest")
async def ingest_documents(request: IngestRequest):
    """
    Ingest documents into vector DB, BM25, and graph DB.
    Chunks large documents (500 chars) for better retrieval.
    """
    chunked_docs = []

    for doc in request.documents:
        text = doc.text
        base_id = doc.id or str(uuid.uuid4())[:8]

        # Chunk the document (fixed size: 1000 chars, 100 overlap)
        chunks = chunk_text(text)

        for i, chunk in enumerate(chunks):
            chunk_doc = {
                "id": f"{base_id}_chunk_{i}",
                "text": chunk,
                "metadata": {**doc.metadata, "chunk": i, "total_chunks": len(chunks)}
            }
            chunked_docs.append(chunk_doc)

    log.info("documents_chunked", original=len(request.documents), chunks=len(chunked_docs))

    # Extract entities if requested
    if request.extract_entities:
        chunked_docs = entity_extractor.extract_batch(chunked_docs)

    # Ingest into all stores
    result = hybrid_retriever.ingest_documents(chunked_docs)

    log.info("ingest_complete", chunks=len(chunked_docs), **result)
    return {"status": "success", "original_docs": len(request.documents), "chunks": len(chunked_docs), **result}


@router.post("/search")
async def search(query: str, top_k: int = 5):
    """Search across all retrieval methods."""
    context = await hybrid_retriever.retrieve(query, top_k)
    return {
        "query": query,
        "confidence": context.confidence,
        "vector_results": context.vector_results,
        "keyword_results": context.keyword_results,
        "graph_results": context.graph_results,
    }
