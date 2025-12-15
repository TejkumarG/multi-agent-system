"""
GraphRetriever - Entity and relationship search using Neo4j.
"""
from neo4j import GraphDatabase

from common.config import settings
from common.logging import get_logger

log = get_logger("graph_retriever")


class GraphRetriever:
    """Neo4j-based graph search for entities and relationships."""

    def __init__(self):
        self._driver = None
        self._available = None
        self._checked = False

    def _connect(self) -> bool:
        """Lazy connect to Neo4j with timeout."""
        if self._checked:
            return self._available or False
        self._checked = True
        try:
            # Create driver with short connection timeout
            self._driver = GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
                connection_timeout=3,  # 3 second timeout
                max_connection_pool_size=5,
            )
            # Test connection with a query
            with self._driver.session() as session:
                session.run("RETURN 1")
            self._ensure_indexes()
            self._available = True
            log.info("neo4j_connected")
        except Exception as e:
            self._available = False
            self._driver = None
            log.warning("neo4j_unavailable", error=str(e))
        return self._available

    @property
    def driver(self):
        if not self._connect():
            raise RuntimeError("Neo4j is not available. Start Docker: docker-compose up -d")
        return self._driver

    def is_available(self) -> bool:
        """Check if Neo4j is available."""
        return self._connect()

    def _ensure_indexes(self):
        """Create indexes for faster search."""
        with self._driver.session() as session:
            session.run("CREATE INDEX IF NOT EXISTS FOR (e:Entity) ON (e.name)")
            session.run("CREATE INDEX IF NOT EXISTS FOR (d:Document) ON (d.id)")

    def close(self):
        self.driver.close()

    async def search(self, query: str, top_k: int = 5) -> list[dict]:
        """Fuzzy search for entities - matches name, type, or related entities."""
        with self.driver.session() as session:
            # Fuzzy search with NULL handling
            result = session.run(
                """
                MATCH (e:Entity)
                OPTIONAL MATCH (e)-[r]-(related)
                WITH e, collect(DISTINCT {rel: type(r), target: related.name, targetType: related.type}) as relations
                WHERE toLower(e.name) CONTAINS toLower($search_term)
                   OR (e.type IS NOT NULL AND toLower(e.type) CONTAINS toLower($search_term))
                   OR ANY(rel IN relations WHERE rel.target IS NOT NULL AND toLower(rel.target) CONTAINS toLower($search_term))
                   OR ANY(rel IN relations WHERE rel.targetType IS NOT NULL AND toLower(rel.targetType) CONTAINS toLower($search_term))
                RETURN e.name as entity, e.type as type, relations[..5] as relations
                LIMIT $limit
                """,
                search_term=query,
                limit=top_k,
            )

            results = [
                {
                    "entity": record["entity"],
                    "type": record["type"],
                    "relations": record["relations"],
                }
                for record in result
            ]

        log.info("graph_search", query=query[:50], results=len(results))
        return results

    def ingest_entities(self, entities: list[dict], doc_id: str = None) -> int:
        """
        Ingest entities and relationships, linked to source document.
        Each entity: {"name": str, "type": str, "relations": [{"type": str, "target": str}]}
        """
        with self.driver.session() as session:
            # Create document node if doc_id provided
            if doc_id:
                session.run(
                    "MERGE (d:Document {id: $doc_id})",
                    doc_id=doc_id
                )

            for entity in entities:
                # Create entity
                session.run(
                    """
                    MERGE (e:Entity {name: $name})
                    SET e.type = $type
                    """,
                    name=entity["name"],
                    type=entity.get("type", "Unknown"),
                )

                # Link entity to document
                if doc_id:
                    session.run(
                        """
                        MATCH (e:Entity {name: $name})
                        MATCH (d:Document {id: $doc_id})
                        MERGE (e)-[:MENTIONED_IN]->(d)
                        """,
                        name=entity["name"],
                        doc_id=doc_id,
                    )

                # Create relationships between entities
                for rel in entity.get("relations", []):
                    session.run(
                        """
                        MERGE (e:Entity {name: $name})
                        MERGE (t:Entity {name: $target})
                        MERGE (e)-[r:RELATES {type: $rel_type}]->(t)
                        """,
                        name=entity["name"],
                        target=rel["target"],
                        rel_type=rel["type"],
                    )

        log.info("entities_ingested", count=len(entities), doc_id=doc_id)
        return len(entities)


# Singleton
graph_retriever = GraphRetriever()
