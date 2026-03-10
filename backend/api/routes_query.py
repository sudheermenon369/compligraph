from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from models import QueryRequest, QueryResponse

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/query", response_model=QueryResponse)
def run_query(body: QueryRequest, request: Request):
    """
    Main Graph RAG endpoint.
    Accepts a question + optional chat history, returns answer + subgraph.
    """
    pipeline = request.app.state.pipeline

    if not pipeline:
        raise HTTPException(status_code=503, detail="RAG pipeline not initialised.")

    history = [{"role": m.role, "content": m.content} for m in (body.history or [])]

    try:
        result = pipeline.query(body.question, history=history)
    except Exception as e:
        logger.exception("Pipeline error for question '%s': %s", body.question[:80], e)
        raise HTTPException(status_code=500, detail=str(e))

    return QueryResponse(
        answer=result["answer"],
        sources=result["sources"],
        subgraph=result["subgraph"],
        tokens_used=result["tokens_used"],
    )
