from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import uuid
from typing import Dict, List

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, UploadFile, File
from models import IngestResponse, IngestStatus

logger = logging.getLogger(__name__)
router = APIRouter()

# In-memory job store (sufficient for single-server local use)
_jobs: Dict[str, Dict] = {}


def _update_job(job_id: str, status: str, progress: int, message: str,
                result=None, error=None):
    _jobs[job_id] = {
        "job_id": job_id,
        "status": status,
        "progress": progress,
        "message": message,
        "result": result,
        "error": error,
    }


def _run_ingestion_job(job_id: str, ttl_paths: List[str], app_state) -> None:
    """
    Background task: wipe graph and ingest one or more TTL files sequentially.
    First file wipes the graph; subsequent files are appended.
    """
    try:
        from ingestion.ttl_parser import TTLParser
        from ingestion.embedder import NodeEmbedder
        from ingestion.neo4j_loader import Neo4jLoader
        from config import settings

        loader: Neo4jLoader = app_state.loader
        embedder: NodeEmbedder = app_state.embedder
        parser = TTLParser()

        total_nodes = 0
        total_rels = 0
        total_embeddings = 0
        n_files = len(ttl_paths)

        for i, ttl_path in enumerate(ttl_paths):
            file_label = f"file {i + 1}/{n_files}"

            # Step 1: Parse
            progress_base = int(i / n_files * 90)
            _update_job(job_id, "parsing", progress_base + 5,
                        f"Parsing TTL {file_label}...")
            nodes, relationships, metadata = parser.parse(ttl_path)
            logger.info("[job %s] %s — parsed %d nodes, %d rels",
                        job_id, file_label, len(nodes), len(relationships))

            # Step 2: Embed
            _update_job(job_id, "embedding", progress_base + 20,
                        f"Generating embeddings for {len(nodes)} nodes ({file_label})...")
            nodes = embedder.embed_nodes(nodes)

            # Step 3: Wipe (first file only) and load
            if i == 0:
                _update_job(job_id, "loading", progress_base + 40,
                            f"Wiping existing graph and loading {file_label}...")
                loader.drop_indexes()
                loader.clear_graph()
            else:
                _update_job(job_id, "loading", progress_base + 40,
                            f"Appending {file_label} to graph...")

            node_count = loader.load_nodes(nodes)
            rel_count = loader.load_relationships(relationships)
            total_nodes += node_count
            total_rels += rel_count
            total_embeddings += len(nodes)

        # Step 4: Rebuild indexes once after all files are loaded
        _update_job(job_id, "indexing", 90, "Rebuilding vector and text indexes...")
        loader.create_indexes()

        # Step 5: Generate and store domain-specific system prompt
        _update_job(job_id, "indexing", 95, "Generating domain system prompt...")
        from llm.claude_client import ClaudeClient
        from config import settings
        claude = ClaudeClient(settings.ANTHROPIC_API_KEY)
        system_prompt = claude.generate_system_prompt(metadata)
        loader.store_ontology_metadata(metadata, system_prompt)

        result = {
            "nodes_loaded": total_nodes,
            "relationships_loaded": total_rels,
            "embedding_count": total_embeddings,
            "files_ingested": n_files,
        }
        _update_job(job_id, "done", 100, "Ingestion complete.", result=result)
        logger.info("[job %s] Done: %s", job_id, result)

    except Exception as e:
        logger.exception("[job %s] Ingestion failed: %s", job_id, e)
        _update_job(job_id, "error", 0, f"Ingestion failed: {str(e)}")
    finally:
        for ttl_path in ttl_paths:
            try:
                os.unlink(ttl_path)
            except OSError:
                pass


@router.post("/ingest", response_model=IngestResponse, status_code=202)
async def ingest_ttl(
    request: Request,
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
):
    """
    Upload one or more .ttl files, wipe the existing graph, and rebuild.
    When multiple files are provided, they are ingested sequentially (first wipes, rest append).
    Returns a job_id for polling status.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    for f in files:
        if not f.filename.endswith(".ttl"):
            raise HTTPException(
                status_code=400,
                detail=f"Only .ttl (Turtle/RDF) files are accepted. Got: {f.filename}",
            )

    # Save all files to temp paths (background task needs them after request closes)
    tmp_paths: List[str] = []
    for f in files:
        content = await f.read()
        tmp = tempfile.NamedTemporaryFile(suffix=".ttl", delete=False)
        tmp.write(content)
        tmp.close()
        tmp_paths.append(tmp.name)

    job_id = str(uuid.uuid4())[:8]
    _update_job(job_id, "pending", 0, f"Job queued ({len(files)} file(s)).")

    background_tasks.add_task(_run_ingestion_job, job_id, tmp_paths, request.app.state)

    return IngestResponse(job_id=job_id, message=f"Ingestion started ({len(files)} file(s)).")


@router.get("/ingest/status/{job_id}", response_model=IngestStatus)
def get_ingest_status(job_id: str):
    """Poll the status of an ingestion job."""
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")
    return IngestStatus(**{k: v for k, v in job.items() if k != "error"})
