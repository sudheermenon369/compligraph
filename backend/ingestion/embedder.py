from __future__ import annotations

import logging
from typing import Dict, Any, List

import voyageai

logger = logging.getLogger(__name__)

VOYAGE_MODEL = "voyage-3-lite"
EXPECTED_DIMS = 512  # voyage-3-lite produces 512-dim vectors


class NodeEmbedder:
    """Generates vector embeddings for graph nodes using Voyage AI voyage-3-lite."""

    def __init__(self, api_key: str):
        self.client = voyageai.Client(api_key=api_key)

    def embed_nodes(self, nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Batch-embed all node texts. Returns nodes with 'embedding' field populated.
        Uses input_type='document' for indexing.
        """
        texts = [n["textForEmbedding"] for n in nodes]
        if not texts:
            return nodes

        logger.info("Embedding %d nodes with %s...", len(texts), VOYAGE_MODEL)
        response = self.client.embed(texts, model=VOYAGE_MODEL, input_type="document")

        assert len(response.embeddings[0]) == EXPECTED_DIMS, (
            f"Expected {EXPECTED_DIMS}-dim embeddings, got {len(response.embeddings[0])}"
        )

        for node, embedding in zip(nodes, response.embeddings):
            node["embedding"] = embedding

        logger.info("Embedding complete. Total tokens used: %d", response.total_tokens)
        return nodes

    def embed_query(self, query: str) -> List[float]:
        """
        Embed a user query for vector search.
        Uses input_type='query' — critical distinction for retrieval quality.
        """
        response = self.client.embed([query], model=VOYAGE_MODEL, input_type="query")
        return response.embeddings[0]
