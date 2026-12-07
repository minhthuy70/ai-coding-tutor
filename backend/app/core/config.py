import os
import json
from pathlib import Path
from typing import List, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
_ENV_FILE = _ROOT_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(_ENV_FILE), ".env", "../.env"],
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

    PROJECT_NAME: str = "AI-Powered Coding Tutor & Auto-Grader"
    API_V1_STR: str = "/api"
    
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres_dev_password@postgres:5432/ai_coding_tutor"
    
    # Redis
    REDIS_URL: str = "redis://redis:6379/0"
    
    # CORS
    BACKEND_CORS_ORIGINS: Union[List[str], str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # AI & RAG Configuration
    AI_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3-flash-preview"
    CHROMA_DB_DIR: str = "data/09_chromadb"
    RAG_TOP_K: int = 5
    RAG_DENSE_TOP_K: int = 100
    RAG_LEXICAL_TOP_K: int = 100
    RAG_RRF_K0: int = 40
    RAG_DENSE_WEIGHT: float = 1.0
    RAG_LEXICAL_WEIGHT: float = 0.8
    RAG_RRF_CANDIDATE_TOP_K: int = 25
    RAG_ENABLE_RERANKER: bool = True
    RAG_RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"
    RAG_TOP_K_RERANK: int = 15
    RAG_RERANKER_MAX_LENGTH: int = 256
    RAG_RERANKER_WEIGHT: float = 0.85
    RAG_RRF_BLEND_WEIGHT: float = 0.15
    RAG_ENABLE_DENSE_ENCODER: bool = True
    RAG_QWEN_MODEL: str = "Qwen/Qwen3-Embedding-0.6B"
    RAG_JINA_MODEL: str = "jinaai/jina-embeddings-v2-base-code"
    RAG_QWEN_QUERY_INSTRUCTION: str = (
        "Instruct: Given a programming tutoring question, retrieve relevant textbook explanations, "
        "syntax specifications, or debugging passages.\nQuery: "
    )
    RAG_DENSE_MAX_LENGTH: int = 512
    RAG_LOCAL_FILES_ONLY: bool = True
    RAG_CHUNKS_PATH: str = "data/06_rag_dataset/chunks/all_chunks.json"
    RAG_BENCHMARK_EMBEDDINGS_PATH: str = "data/04_benchmark/benchmark_36q_query_embeddings.json"
    RAG_EVAL_100_QUERIES_PATH: str = "data/04_benchmark/eval_queries_100_331docs.json"
    RAG_EVAL_100_EMBEDDINGS_PATH: str = "data/04_benchmark/eval_queries_100_331docs_embeddings.json"
    RAG_QUERY_CACHE_SIZE: int = 256

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, str):
            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    return parsed
            except Exception:
                pass
        return v if isinstance(v, list) else []


settings = Settings()
