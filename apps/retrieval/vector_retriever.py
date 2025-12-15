"""
VectorRetriever - Semantic search + Keyword search using Qdrant + OpenAI embeddings.
"""
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, TextIndexParams, TokenizerType, PayloadSchemaType
from qdrant_client.models import Filter, FieldCondition, MatchText
from openai import OpenAI

from common.config import settings
from common.logging import get_logger

log = get_logger("vector_retriever")


class VectorRetriever:
    """Qdrant-based vector search with OpenAI embeddings."""

    def __init__(self):
        self._client = None
        self._openai = None
        self.collection = settings.qdrant_collection
        self.dim = settings.embedding_dimensions
        self._available = None

    def _connect(self) -> bool:
        """Lazy connect to Qdrant."""
        if self._available is not None:
            return self._available
        try:
            self._client = QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)
            self._openai = OpenAI(api_key=settings.openai_api_key)
            self._ensure_collection()
            self._available = True
            log.info("qdrant_connected")
        except Exception as e:
            self._available = False
            log.warning("qdrant_unavailable", error=str(e))
        return self._available

    def _recover_collection(self):
        """Recreate collection if it was deleted."""
        log.info("recovering_collection", reason="collection_deleted")
        self._available = None
        self._connect()

    @property
    def client(self):
        if not self._connect():
            raise RuntimeError("Qdrant is not available. Start Docker: docker-compose up -d")
        return self._client

    @property
    def openai(self):
        if self._openai is None:
            self._openai = OpenAI(api_key=settings.openai_api_key)
        return self._openai

    def _ensure_collection(self):
        """Create collection if not exists, with text index for keyword search."""
        collections = self._client.get_collections().collections
        if not any(c.name == self.collection for c in collections):
            self._client.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(size=self.dim, distance=Distance.COSINE),
            )
            log.info("collection_created", name=self.collection)

        # Create text index on "text" field for keyword/full-text search
        try:
            self._client.create_payload_index(
                collection_name=self.collection,
                field_name="text",
                field_schema=TextIndexParams(
                    type="text",
                    tokenizer=TokenizerType.WORD,
                    min_token_len=2,
                    max_token_len=20,
                    lowercase=True,
                ),
            )
            log.info("text_index_created", collection=self.collection)
        except Exception:
            pass  # Index already exists

    def is_available(self) -> bool:
        """Check if Qdrant is available."""
        return self._connect()

    def _embed(self, text: str) -> list[float]:
        """Generate embedding using OpenAI."""
        response = self.openai.embeddings.create(
            model=settings.embedding_model,
            input=text,
        )
        return response.data[0].embedding

    async def search(self, query: str, top_k: int = 5) -> list[dict]:
        """Pure semantic search."""
        embedding = self._embed(query)

        try:
            results = self.client.query_points(
                collection_name=self.collection,
                query=embedding,
                limit=top_k,
            ).points
        except Exception as e:
            if "doesn't exist" in str(e):
                self._recover_collection()
                results = self.client.query_points(
                    collection_name=self.collection,
                    query=embedding,
                    limit=top_k,
                ).points
            else:
                raise

        log.info("vector_search", query=query[:50], results=len(results))

        return [
            {
                "id": str(r.id),
                "score": r.score,
                "text": r.payload.get("text", ""),
                "metadata": r.payload.get("metadata", {}),
            }
            for r in results
        ]

    async def keyword_search(self, query: str, top_k: int = 5) -> list[dict]:
        """Full-text keyword search using Qdrant text index."""
        scroll_filter = Filter(
            must=[
                FieldCondition(
                    key="text",
                    match=MatchText(text=query),
                )
            ]
        )
        try:
            results = self.client.scroll(
                collection_name=self.collection,
                scroll_filter=scroll_filter,
                limit=top_k,
                with_payload=True,
            )[0]
        except Exception as e:
            if "doesn't exist" in str(e):
                self._recover_collection()
                results = self.client.scroll(
                    collection_name=self.collection,
                    scroll_filter=scroll_filter,
                    limit=top_k,
                    with_payload=True,
                )[0]
            else:
                raise

        log.info("keyword_search", query=query[:50], results=len(results))

        return [
            {
                "id": str(r.id),
                "score": 1.0,  # Qdrant text match doesn't return score
                "text": r.payload.get("text", ""),
                "metadata": r.payload.get("metadata", {}),
            }
            for r in results
        ]

    def ingest(self, documents: list[dict]) -> int:
        """
        Ingest documents into vector store.
        Each doc: {"id": str, "text": str, "metadata": dict}
        """
        import uuid
        points = []
        for doc in documents:
            embedding = self._embed(doc["text"])
            # Qdrant requires UUID or integer - generate UUID, store original ID in metadata
            original_id = doc.get("id") or str(uuid.uuid4())[:8]
            point_id = str(uuid.uuid4())  # Always use valid UUID for Qdrant
            metadata = doc.get("metadata", {})
            metadata["original_id"] = original_id  # Keep original ID in payload
            point = PointStruct(
                id=point_id,
                vector=embedding,
                payload={"text": doc["text"], "metadata": metadata},
            )
            points.append(point)

        try:
            self.client.upsert(collection_name=self.collection, points=points)
        except Exception as e:
            if "doesn't exist" in str(e):
                self._recover_collection()
                self.client.upsert(collection_name=self.collection, points=points)
            else:
                raise
        log.info("documents_ingested", count=len(points))
        return len(points)


# Singleton
vector_retriever = VectorRetriever()
