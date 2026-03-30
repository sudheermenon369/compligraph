"""
CLI entrypoint for ingesting the RBI Master Circular TTL file into Neo4j.

Usage:
    cd backend
    python -m ingestion.run_ingestion
    python -m ingestion.run_ingestion --ttl /path/to/file.ttl --append
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

from neo4j import GraphDatabase

# Allow running as: python -m ingestion.run_ingestion from backend/
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import settings
from ingestion.ttl_parser import TTLParser
from ingestion.embedder import NodeEmbedder
from ingestion.neo4j_loader import Neo4jLoader
from llm.claude_client import ClaudeClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def run(ttl_path: str, append: bool = False) -> dict:
    """
    Full ingestion pipeline.

    Args:
        ttl_path: Path to the .ttl file.
        append: If True, skip graph wipe (for development convenience).

    Returns:
        Summary dict with counts and duration.
    """
    start = time.time()

    # 1. Parse TTL
    logger.info("Step 1/4 — Parsing TTL: %s", ttl_path)
    parser = TTLParser()
    nodes, relationships, metadata = parser.parse(ttl_path)
    logger.info("  → %d nodes, %d relationships parsed", len(nodes), len(relationships))

    # 2. Generate embeddings
    logger.info("Step 2/4 — Generating embeddings (voyage-3-lite)...")
    embedder = NodeEmbedder(settings.VOYAGE_API_KEY)
    nodes = embedder.embed_nodes(nodes)
    logger.info("  → Embeddings generated for %d nodes", len(nodes))

    # 3. Connect to Neo4j and load
    logger.info("Step 3/4 — Connecting to Neo4j at %s...", settings.NEO4J_URI)
    driver = GraphDatabase.driver(
        settings.NEO4J_URI,
        auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
    )
    loader = Neo4jLoader(driver)

    if not append:
        logger.info("  → Clearing existing graph (use --append to skip)...")
        loader.drop_indexes()
        loader.clear_graph()

    logger.info("  → Loading nodes...")
    node_count = loader.load_nodes(nodes)
    logger.info("  → Loading relationships...")
    rel_count = loader.load_relationships(relationships)

    # 4. Create indexes
    logger.info("Step 4/4 — Creating indexes...")
    loader.create_indexes()

    # 5. Generate and store domain-specific system prompt
    logger.info("Step 5/5 — Generating system prompt from ontology metadata...")
    claude = ClaudeClient(settings.ANTHROPIC_API_KEY)
    system_prompt = claude.generate_system_prompt(metadata)
    loader.store_ontology_metadata(metadata, system_prompt)
    logger.info("  → System prompt stored")

    driver.close()

    elapsed = round(time.time() - start, 2)
    summary = {
        "nodes_loaded": node_count,
        "relationships_loaded": rel_count,
        "embedding_count": len(nodes),
        "duration_seconds": elapsed,
    }
    logger.info("Ingestion complete in %.2fs: %s", elapsed, summary)
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Ingest one or more TTL files into Neo4j")
    ap.add_argument(
        "--ttl",
        action="append",
        default=None,
        metavar="PATH",
        help="Path to a .ttl file (repeat for multiple files, e.g. --ttl a.ttl --ttl b.ttl)",
    )
    ap.add_argument(
        "--append",
        action="store_true",
        help="Skip graph wipe before the first file (additive mode, for development)",
    )
    args = ap.parse_args()

    ttl_paths = args.ttl or [settings.TTL_PATH]

    for i, raw_path in enumerate(ttl_paths):
        ttl_path = str(Path(raw_path).resolve())
        if not Path(ttl_path).exists():
            logger.error("TTL file not found: %s", ttl_path)
            sys.exit(1)
        # First file respects --append flag; subsequent files always append
        append = args.append if i == 0 else True
        logger.info("--- Ingesting file %d/%d: %s (append=%s) ---",
                    i + 1, len(ttl_paths), ttl_path, append)
        run(ttl_path, append=append)


if __name__ == "__main__":
    main()
