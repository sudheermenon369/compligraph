from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from models import HealthResponse, SchemaResponse

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health_check(request: Request):
    """Liveness check: Neo4j connection + vector index readiness."""
    loader = request.app.state.loader
    neo4j_ok = False
    node_count = 0
    vec_ready = False

    try:
        node_count = loader.get_node_count()
        neo4j_ok = True
        vec_ready = loader.is_vector_index_ready()
    except Exception as e:
        logger.warning("Health check Neo4j error: %s", e)

    return HealthResponse(
        status="ok" if neo4j_ok else "degraded",
        neo4j_connected=neo4j_ok,
        node_count=node_count,
        vector_index_ready=vec_ready,
    )


@router.get("/api/schema", response_model=SchemaResponse)
def get_schema(request: Request):
    """Return the current graph schema: labels, rel types, counts."""
    driver = request.app.state.neo4j_driver
    labels = []
    rel_types = []
    node_count = 0
    rel_count = 0

    with driver.session() as session:
        for rec in session.run("CALL db.labels() YIELD label RETURN label"):
            labels.append(rec["label"])
        for rec in session.run("CALL db.relationshipTypes() YIELD relationshipType RETURN relationshipType"):
            rel_types.append(rec["relationshipType"])
        r = session.run("MATCH (n) RETURN count(n) AS cnt").single()
        node_count = r["cnt"] if r else 0
        r = session.run("MATCH ()-[r]->() RETURN count(r) AS cnt").single()
        rel_count = r["cnt"] if r else 0

    return SchemaResponse(
        node_labels=labels,
        relationship_types=rel_types,
        node_count=node_count,
        relationship_count=rel_count,
    )
