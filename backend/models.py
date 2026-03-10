from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str


class QueryRequest(BaseModel):
    question: str
    history: Optional[List[ChatMessage]] = []


class GraphNode(BaseModel):
    id: str
    label: str
    types: List[str]
    properties: Dict[str, Any]


class GraphEdge(BaseModel):
    source: str
    target: str
    type: str


class SubGraph(BaseModel):
    nodes: List[GraphNode]
    edges: List[GraphEdge]
    seed_node_ids: List[str]


class SourceRef(BaseModel):
    label: str
    text: str
    score: float


class QueryResponse(BaseModel):
    answer: str
    sources: List[SourceRef]
    subgraph: SubGraph
    tokens_used: Dict[str, int]


class HealthResponse(BaseModel):
    status: str
    neo4j_connected: bool
    node_count: int
    vector_index_ready: bool


class IngestResponse(BaseModel):
    job_id: str
    message: str


class IngestStatus(BaseModel):
    job_id: str
    status: str  # "pending" | "parsing" | "embedding" | "loading" | "indexing" | "done" | "error"
    progress: int  # 0-100
    message: str
    result: Optional[Dict[str, Any]] = None


class SchemaResponse(BaseModel):
    node_labels: List[str]
    relationship_types: List[str]
    node_count: int
    relationship_count: int
