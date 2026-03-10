from __future__ import annotations

import logging
from typing import List, Optional

from fastapi import APIRouter, Query, Request
from models import SubGraph, GraphNode, GraphEdge

logger = logging.getLogger(__name__)
router = APIRouter()


def _query_full_graph(driver, limit: int = 100):
    """Return all nodes and relationships up to limit."""
    nodes = {}
    edges = []

    with driver.session() as session:
        # Nodes
        records = session.run(
            "MATCH (n) WHERE NOT 'OWLClass' IN labels(n) "
            "RETURN n.uri AS uri, n.rdfsLabel AS label, "
            "labels(n) AS types, properties(n) AS props "
            "LIMIT $limit",
            limit=limit,
        )
        for rec in records:
            uri = rec["uri"]
            if uri:
                types = [t for t in (rec["types"] or []) if t != "OWLNamedIndividual"]
                nodes[uri] = GraphNode(
                    id=uri,
                    label=rec["label"] or uri.rsplit("#", 1)[-1],
                    types=types,
                    properties={
                        k: v for k, v in (rec["props"] or {}).items()
                        if k not in ("embedding", "textForEmbedding")
                    },
                )

        # Relationships
        records = session.run(
            "MATCH (a)-[r]->(b) "
            "RETURN a.uri AS from_uri, type(r) AS rel_type, b.uri AS to_uri "
            "LIMIT $limit",
            limit=limit * 3,
        )
        for rec in records:
            if rec["from_uri"] and rec["to_uri"]:
                edges.append(GraphEdge(
                    source=rec["from_uri"],
                    target=rec["to_uri"],
                    type=rec["rel_type"],
                ))

    return SubGraph(nodes=list(nodes.values()), edges=edges, seed_node_ids=[])


@router.get("/nodes", response_model=SubGraph)
def get_full_graph(request: Request, limit: int = Query(default=100, le=500)):
    """Return the full graph for initial visualization."""
    driver = request.app.state.neo4j_driver
    return _query_full_graph(driver, limit=limit)


@router.get("/explore", response_model=SubGraph)
def explore_node(
    request: Request,
    uri: str = Query(..., description="Full URI of the node to expand"),
    hops: int = Query(default=2, ge=1, le=3),
):
    """Expand a specific node by URI and return its neighbourhood."""
    expander = request.app.state.expander
    embedder = request.app.state.embedder

    # Build a mock seed node for the expander
    driver = request.app.state.neo4j_driver
    with driver.session() as session:
        rec = session.run(
            "MATCH (n {uri: $uri}) RETURN n.rdfsLabel AS label, labels(n) AS types, "
            "properties(n) AS props",
            uri=uri,
        ).single()

    if not rec:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Node not found: {uri}")

    types = [t for t in (rec["types"] or []) if t != "OWLNamedIndividual"]
    seed = [{
        "uri": uri,
        "label": rec["label"] or uri.rsplit("#", 1)[-1],
        "nodeLabels": types,
        "props": {k: v for k, v in (rec["props"] or {}).items()
                  if k not in ("embedding", "textForEmbedding")},
        "score": 1.0,
    }]

    raw = expander.expand(seed, hops=hops)

    from graphrag.pipeline import GraphRAGPipeline
    pipeline = request.app.state.pipeline
    subgraph = pipeline._raw_to_subgraph(raw)
    return subgraph
