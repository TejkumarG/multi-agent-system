"""
EntityExtractor - Extracts entities and relationships using gpt-4o-mini.
"""
import json
from openai import OpenAI

from common.config import settings
from common.logging import get_logger

log = get_logger("entity_extractor")

EXTRACTION_PROMPT = """Extract entities and relationships from the text.
Return JSON with this format:
{
  "entities": [
    {"name": "entity name", "type": "Person|Organization|Concept|Technology|etc",
     "relations": [{"type": "relation_type", "target": "other entity"}]}
  ]
}

Only return JSON, no other text."""

QUERY_EXTRACTION_PROMPT = """Extract key search terms and entities from this query.
Return JSON: {"terms": ["term1", "term2"]}
Include: names, roles, concepts, technologies mentioned.
Only return JSON, no other text."""


class EntityExtractor:
    """Extracts entities using gpt-4o-mini for GraphRAG."""

    def __init__(self):
        self.client = OpenAI(api_key=settings.openai_api_key)
        self.model = settings.model  # gpt-4o-mini

    def extract(self, text: str) -> list[dict]:
        """Extract entities and relationships from text."""
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": EXTRACTION_PROMPT},
                    {"role": "user", "content": text[:4000]},  # Limit input
                ],
                temperature=0,
            )

            content = response.choices[0].message.content.strip()
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]

            data = json.loads(content)
            entities = data.get("entities", [])

            log.info("entities_extracted", count=len(entities), text_len=len(text))
            return entities

        except Exception as e:
            log.error("extraction_error", error=str(e))
            return []

    def extract_batch(self, documents: list[dict]) -> list[dict]:
        """Extract entities from multiple documents."""
        for doc in documents:
            entities = self.extract(doc["text"])
            doc["entities"] = entities
        return documents

    def extract_query_terms(self, query: str) -> list[str]:
        """Extract search terms from a query for graph search."""
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": QUERY_EXTRACTION_PROMPT},
                    {"role": "user", "content": query},
                ],
                temperature=0,
            )

            content = response.choices[0].message.content.strip()
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]

            data = json.loads(content)
            terms = data.get("terms", [])

            log.info("query_terms_extracted", query=query[:50], terms=terms)
            return terms

        except Exception as e:
            log.error("query_extraction_error", error=str(e))
            return [query]  # Fallback to original query


# Singleton
entity_extractor = EntityExtractor()
