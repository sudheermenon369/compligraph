from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from neo4j import Driver

from graphrag.vector_search import VectorSearcher
from graphrag.graph_expander import GraphExpander
from graphrag.context_builder import ContextBuilder
from ingestion.embedder import NodeEmbedder
from ingestion.neo4j_loader import Neo4jLoader
from llm.claude_client import ClaudeClient
from models import SubGraph, GraphNode, GraphEdge, SourceRef

logger = logging.getLogger(__name__)


class GraphRAGPipeline:
    """
    Orchestrates the full Graph RAG pipeline:
    query → embed → vector search → graph expansion → context build → LLM generation
    """

    def __init__(self, driver: Driver, embedder: NodeEmbedder, claude: ClaudeClient,
                 top_k: int = 5, graph_hops: int = 2, max_nodes: int = 30):
        self.searcher = VectorSearcher(driver, embedder)
        self.expander = GraphExpander(driver, max_nodes=max_nodes)
        self.builder = ContextBuilder()
        self.claude = claude
        self.loader = Neo4jLoader(driver)
        self.top_k = top_k
        self.graph_hops = graph_hops

    def query(
        self,
        question: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """
        Run a full Graph RAG query.

        Returns:
            {answer, sources, subgraph (SubGraph model), tokens_used}
        """
        # Stage 1: Vector search
        seed_nodes = self.searcher.search(question, top_k=self.top_k)

        if not seed_nodes:
            logger.warning("No seed nodes found for query: %s", question[:80])
            return {
                "answer": (
                    "I could not find relevant information in the knowledge graph "
                    "for your question. Please ensure the graph has been ingested "
                    "and try rephrasing your query."
                ),
                "sources": [],
                "subgraph": SubGraph(nodes=[], edges=[], seed_node_ids=[]),
                "tokens_used": {"input_tokens": 0, "output_tokens": 0},
            }

        # Stage 2: Graph expansion
        subgraph_raw = self.expander.expand(seed_nodes, hops=self.graph_hops)

        # Stage 3: Context building
        context = self.builder.build(subgraph_raw, question)

        # Stage 4: LLM generation (use stored domain system prompt)
        system_prompt = self._fetch_system_prompt()
        llm_result = self.claude.generate(question, context, history or [],
                                          system_prompt=system_prompt or None)

        # Stage 5: Build response
        subgraph = self._raw_to_subgraph(subgraph_raw)
        sources = [
            SourceRef(label=n["label"], text=n.get("text", ""), score=round(n["score"], 3))
            for n in seed_nodes
        ]

        return {
            "answer": llm_result["answer"],
            "sources": sources,
            "subgraph": subgraph,
            "tokens_used": llm_result["usage"],
        }

    def _fetch_system_prompt(self) -> str:
        """Load the Claude-generated system prompt stored at ingestion time."""
        try:
            return self.loader.fetch_system_prompt()
        except Exception as e:
            logger.warning("Could not fetch system prompt from Neo4j: %s", e)
            return ""

    def _raw_to_subgraph(self, raw: Dict[str, Any]) -> SubGraph:
        """Convert internal subgraph dict to Pydantic SubGraph model."""
        nodes = [
            GraphNode(
                id=uri,
                label=n.get("label", uri.rsplit("#", 1)[-1]),
                types=n.get("types", []),
                properties=n.get("properties", {}),
            )
            for uri, n in raw["nodes"].items()
            if "OWLClass" not in n.get("types", [])
        ]
        edges = [
            GraphEdge(
                source=e["from_uri"],
                target=e["to_uri"],
                type=e["rel_type"],
            )
            for e in raw["edges"]
        ]
        return SubGraph(
            nodes=nodes,
            edges=edges,
            seed_node_ids=raw["seed_uris"],
        )
