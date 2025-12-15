"""
HybridRetriever - Combines Vector + Keyword (Qdrant) + Graph search.
"""
from common.logging import get_logger
from common.models import ContextBundle
from apps.retrieval.vector_retriever import vector_retriever
from apps.retrieval.graph_retriever import graph_retriever
from apps.retrieval.entity_extractor import entity_extractor

log = get_logger("retrieval")


class HybridRetriever:
    """Combines Qdrant vector + Qdrant keyword + Neo4j graph search."""

    def __init__(self):
        self.vector = vector_retriever
        self.graph = graph_retriever

    def _doc_exists(self, doc_id: str) -> bool:
        """Check if document already exists in Qdrant."""
        try:
            if not self.vector.is_available():
                return False
            result = self.vector.client.retrieve(
                collection_name=self.vector.collection,
                ids=[doc_id],
            )
            return len(result) > 0
        except Exception:
            return False

    async def retrieve(self, query: str, top_k: int = 5) -> ContextBundle:
        """
        Retrieve context from all sources.
        Returns merged and scored context bundle.
        """
        # Extract entities from query first
        query_terms = entity_extractor.extract_query_terms(query)

        # Vector: pure semantic (graceful fallback)
        vec_results = []
        try:
            if self.vector.is_available():
                vec_results = await self.vector.search(query, top_k)
        except Exception as e:
            log.warning("vector_search_failed", error=str(e))

        # Keyword: full-text search in Qdrant
        kw_results = []
        try:
            if self.vector.is_available():
                kw_results = await self.vector.keyword_search(query, top_k)
        except Exception as e:
            log.warning("keyword_search_failed", error=str(e))

        # Graph search (graceful fallback)
        graph_results = []
        try:
            if self.graph.is_available():
                seen_entities = set()
                for term in query_terms:
                    results = await self.graph.search(term, top_k)
                    for r in results:
                        if r["entity"] not in seen_entities:
                            seen_entities.add(r["entity"])
                            graph_results.append(r)
                graph_results = graph_results[:top_k]
        except Exception as e:
            log.warning("graph_search_failed", error=str(e))

        # Calculate confidence based on result quality
        confidence = self._calculate_confidence(vec_results, kw_results, graph_results)

        bundle = ContextBundle(
            query=query,
            query_entities=query_terms,
            vector_results=vec_results,
            keyword_results=kw_results,
            graph_results=graph_results,
            confidence=confidence,
        )

        log.info(
            "hybrid_retrieve",
            query=query[:50],
            vector_count=len(vec_results),
            keyword_count=len(kw_results),
            graph_count=len(graph_results),
            confidence=confidence,
        )

        return bundle

    def _calculate_confidence(
        self, vec: list[dict], kw: list[dict], graph: list[dict]
    ) -> float:
        """Calculate overall confidence score."""
        scores = []

        # Vector score (highest similarity)
        if vec:
            scores.append(vec[0].get("score", 0))

        # Keyword score (normalized BM25)
        if kw:
            max_bm25 = max(r.get("score", 0) for r in kw)
            scores.append(min(max_bm25 / 10, 1.0))  # Normalize

        # Graph score (presence of entities)
        if graph:
            scores.append(0.8)  # Fixed score if entities found

        if not scores:
            return 0.0

        return sum(scores) / len(scores)

    def ingest_documents(self, documents: list[dict]) -> dict:
        """
        Ingest documents into all stores.
        Each doc: {"id": str, "text": str, "metadata": dict, "entities": list}
        """
        # Store simple metadata for Qdrant
        from datetime import datetime

        # Check for duplicates and filter
        new_docs = []
        duplicates = []
        for doc in documents:
            doc_id = doc.get("id")
            if doc_id and self._doc_exists(doc_id):
                duplicates.append(doc_id)
                continue

            meta = doc.setdefault("metadata", {})
            meta["created_at"] = datetime.utcnow().isoformat()
            meta["doc_id"] = doc_id
            if entities := doc.get("entities"):
                meta["entities"] = [e["name"] for e in entities]
            new_docs.append(doc)

        if duplicates:
            log.info("duplicates_skipped", count=len(duplicates), ids=duplicates)

        if not new_docs:
            return {"vector": 0, "entities": 0, "duplicates": len(duplicates)}

        # Ingest into vector store (includes keyword index via text payload)
        vec_count = 0
        try:
            if self.vector.is_available():
                vec_count = self.vector.ingest(new_docs)
        except Exception as e:
            log.warning("vector_ingest_failed", error=str(e))

        # Ingest entities into Neo4j with document links (graceful fallback)
        entity_count = 0
        try:
            if self.graph.is_available():
                for doc in new_docs:
                    if entities := doc.get("entities"):
                        doc_id = doc.get("id")
                        entity_count += self.graph.ingest_entities(entities, doc_id=doc_id)
        except Exception as e:
            log.warning("graph_ingest_failed", error=str(e))

        log.info(
            "hybrid_ingest",
            vector=vec_count,
            entities=entity_count,
        )

        return {"vector": vec_count, "entities": entity_count}


# Singleton
hybrid_retriever = HybridRetriever()
