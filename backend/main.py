from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from neo4j import GraphDatabase

from config import settings
from ingestion.embedder import NodeEmbedder
from ingestion.neo4j_loader import Neo4jLoader
from graphrag.graph_expander import GraphExpander
from graphrag.pipeline import GraphRAGPipeline
from llm.claude_client import ClaudeClient
from api import routes_health, routes_query, routes_graph, routes_ingest

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialise shared resources on startup, clean up on shutdown."""
    logger.info("Connecting to Neo4j at %s...", settings.NEO4J_URI)
    driver = GraphDatabase.driver(
        settings.NEO4J_URI,
        auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
    )

    embedder = NodeEmbedder(settings.VOYAGE_API_KEY)
    loader = Neo4jLoader(driver)
    expander = GraphExpander(driver, max_nodes=settings.MAX_SUBGRAPH_NODES)
    claude = ClaudeClient(settings.ANTHROPIC_API_KEY)
    pipeline = GraphRAGPipeline(
        driver=driver,
        embedder=embedder,
        claude=claude,
        top_k=settings.TOP_K_VECTOR,
        graph_hops=settings.GRAPH_HOPS,
        max_nodes=settings.MAX_SUBGRAPH_NODES,
    )

    # Attach to app state for use in route handlers
    app.state.neo4j_driver = driver
    app.state.embedder = embedder
    app.state.loader = loader
    app.state.expander = expander
    app.state.pipeline = pipeline

    logger.info("Startup complete.")
    yield

    logger.info("Shutting down — closing Neo4j connection.")
    driver.close()


app = FastAPI(
    title="RBI Master Circular Graph RAG API",
    version="1.0.0",
    description="Graph RAG over the RBI Master Circular on Agency Commission ontology.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_health.router)
app.include_router(routes_query.router, prefix="/api")
app.include_router(routes_graph.router, prefix="/api/graph")
app.include_router(routes_ingest.router, prefix="/api")
