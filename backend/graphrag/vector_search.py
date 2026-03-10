from __future__ import annotations

import logging
from typing import Any, Dict, List

from neo4j import Driver

from ingestion.embedder import NodeEmbedder

logger = logging.getLogger(__name__)

VECTOR_INDEX_NAME = "node_embedding_index"
VECTOR_SCORE_THRESHOLD = 0.45


class VectorSearcher:
    """Queries the Neo4j vector index to find seed nodes for graph expansion."""

    def __init__(self, driver: Driver, embedder: NodeEmbedder):
        self.driver = driver
        self.embedder = embedder

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """
        Embed the query and run a vector similarity search against all indexed nodes.
        Returns top-k results above the score threshold.
        """
        query_vec = self.embedder.embed_query(query)

        cypher = (
            "CALL db.index.vector.queryNodes($index, $top_k, $embedding) "
            "YIELD node, score "
            "WHERE score >= $threshold "
            "RETURN node.uri AS uri, "
            "       node.rdfsLabel AS label, "
            "       node.rdfsComment AS comment, "
            "       labels(node) AS nodeLabels, "
            "       score, "
            "       node.textForEmbedding AS textForEmbedding, "
            "       properties(node) AS props "
            "ORDER BY score DESC"
        )

        results = []
        with self.driver.session() as session:
            records = session.run(
                cypher,
                index=VECTOR_INDEX_NAME,
                top_k=top_k,
                embedding=query_vec,
                threshold=VECTOR_SCORE_THRESHOLD,
            )
            for rec in records:
                results.append({
                    "uri": rec["uri"],
                    "label": rec["label"],
                    "comment": rec["comment"],
                    "nodeLabels": [lbl for lbl in rec["nodeLabels"]
                                   if lbl not in ("OWLNamedIndividual",)],
                    "score": rec["score"],
                    "text": rec["textForEmbedding"] or "",
                    "props": {k: v for k, v in rec["props"].items()
                              if k not in ("embedding", "textForEmbedding")},
                })

        logger.info(
            "Vector search for '%s': found %d seed nodes (top_k=%d, threshold=%.2f)",
            query[:60], len(results), top_k, VECTOR_SCORE_THRESHOLD,
        )
        return results
