from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve .env from project root regardless of working directory
_PROJECT_ROOT = Path(__file__).parent.parent
_ENV_FILE = str(_PROJECT_ROOT / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,  # treat empty shell env vars as unset → .env file wins
    )

    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "password"
    ANTHROPIC_API_KEY: str = ""
    VOYAGE_API_KEY: str = ""
    TTL_PATH: str = str(_PROJECT_ROOT / "rbi_circular_ontology.ttl")
    TOP_K_VECTOR: int = 5
    GRAPH_HOPS: int = 2
    MAX_SUBGRAPH_NODES: int = 30
    LOG_LEVEL: str = "INFO"
    APP_ENV: str = "development"


settings = Settings()
