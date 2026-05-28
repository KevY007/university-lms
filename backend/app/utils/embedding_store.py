"""
Per-file vector embedding store backed by Supabase Postgres + pgvector.

Each uploaded PDF gets its own collection named ``file_<upload_id>``. The
``langchain-postgres`` PGVector implementation auto-creates the schema on
first use (we only need the ``vector`` extension, enabled via alembic).

Falls back to the old ChromaDB-on-disk path if ``USE_PGVECTOR`` is unset, so
local dev keeps working without Postgres.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import List

logger = logging.getLogger(__name__)

EMBED_BASE = Path(os.environ.get("EMBED_BASE_DIR", "data/embeddings"))
EMBED_MODEL = "sentence-transformers/all-mpnet-base-v2"
USE_PGVECTOR = os.environ.get("USE_PGVECTOR", "false").lower() == "true"
PG_CONN = os.environ.get("DATABASE_URL", "")

_embeddings_instance = None


def _get_embeddings():
    global _embeddings_instance
    if _embeddings_instance is None:
        try:
            from langchain_huggingface import HuggingFaceEmbeddings
        except ImportError:
            from langchain_community.embeddings import HuggingFaceEmbeddings
        logger.info("[EmbeddingStore] Loading HuggingFace embeddings model (once)…")
        _embeddings_instance = HuggingFaceEmbeddings(model_name=EMBED_MODEL)
        logger.info("[EmbeddingStore] Embeddings model ready.")
    return _embeddings_instance


def _collection_name(upload_id: int) -> str:
    return f"file_{upload_id}"


def _pg_connection_string() -> str:
    """langchain-postgres needs the psycopg3 driver scheme."""
    url = PG_CONN
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def get_embed_dir(upload_id: int) -> Path:
    return EMBED_BASE / f"file_{upload_id}"


def collection_exists(upload_id: int) -> bool:
    if USE_PGVECTOR:
        try:
            from sqlalchemy import create_engine, text
            engine = create_engine(_pg_connection_string())
            with engine.connect() as conn:
                row = conn.execute(
                    text(
                        "SELECT 1 FROM langchain_pg_collection WHERE name = :n LIMIT 1"
                    ),
                    {"n": _collection_name(upload_id)},
                ).fetchone()
                return row is not None
        except Exception as e:
            logger.warning("[EmbeddingStore] pgvector existence check failed: %s", e)
            return False
    d = get_embed_dir(upload_id)
    return d.exists() and any(d.iterdir())


def _load_pdf_splits(pdf_path: str):
    from langchain_community.document_loaders import PyPDFLoader
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    loader = PyPDFLoader(pdf_path)
    docs = loader.load()
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
    return splitter.split_documents(docs)


def build_and_save(upload_id: int, pdf_path: str) -> bool:
    """Build vector store from PDF and persist."""
    try:
        p = Path(pdf_path)
        if not p.exists():
            logger.warning(f"[EmbeddingStore] PDF not found: {pdf_path}")
            return False

        splits = _load_pdf_splits(pdf_path)
        if not splits:
            logger.warning(f"[EmbeddingStore] No text extracted from {pdf_path}")
            return False

        embeddings = _get_embeddings()

        if USE_PGVECTOR:
            from langchain_postgres import PGVector
            PGVector.from_documents(
                documents=splits,
                embedding=embeddings,
                collection_name=_collection_name(upload_id),
                connection=_pg_connection_string(),
                use_jsonb=True,
                pre_delete_collection=True,
            )
            logger.info(
                "[EmbeddingStore] Saved %d chunks to pgvector collection %s",
                len(splits), _collection_name(upload_id),
            )
            return True

        try:
            from langchain_chroma import Chroma
        except ImportError:
            from langchain_community.vectorstores import Chroma
        embed_dir = get_embed_dir(upload_id)
        embed_dir.mkdir(parents=True, exist_ok=True)
        Chroma.from_documents(
            documents=splits,
            embedding=embeddings,
            persist_directory=str(embed_dir),
        )
        logger.info(f"[EmbeddingStore] Saved {len(splits)} chunks to {embed_dir}")
        return True

    except Exception as e:
        logger.error(f"[EmbeddingStore] Failed to build embeddings for upload {upload_id}: {e}")
        return False


def load_retriever(upload_id: int, k: int = 5):
    if not collection_exists(upload_id):
        return None
    try:
        embeddings = _get_embeddings()

        if USE_PGVECTOR:
            from langchain_postgres import PGVector
            vs = PGVector(
                embeddings=embeddings,
                collection_name=_collection_name(upload_id),
                connection=_pg_connection_string(),
                use_jsonb=True,
            )
            return vs.as_retriever(search_kwargs={"k": k})

        try:
            from langchain_chroma import Chroma
        except ImportError:
            from langchain_community.vectorstores import Chroma
        embed_dir = get_embed_dir(upload_id)
        vs = Chroma(persist_directory=str(embed_dir), embedding_function=embeddings)
        return vs.as_retriever(search_kwargs={"k": k})
    except Exception as e:
        logger.error(f"[EmbeddingStore] Failed to load retriever for upload {upload_id}: {e}")
        return None


def load_retriever_or_build(upload_id: int, pdf_path: str, k: int = 6):
    if collection_exists(upload_id):
        r = load_retriever(upload_id, k=k)
        if r:
            logger.info(f"[EmbeddingStore] Using cached embeddings for upload {upload_id}")
            return r

    logger.info(f"[EmbeddingStore] No cache for upload {upload_id}, building now…")
    build_and_save(upload_id, pdf_path)
    r = load_retriever(upload_id, k=k)
    if r:
        return r
    return _build_in_memory(pdf_path, k=k)


def load_course_retriever(upload_ids_and_paths: List[tuple], k: int = 5):
    retrievers = []
    for uid, pdf_path in upload_ids_and_paths:
        r = load_retriever_or_build(uid, pdf_path, k=k)
        if r:
            retrievers.append(r)

    if not retrievers:
        return None
    if len(retrievers) == 1:
        return retrievers[0]
    return _MultiRetriever(retrievers, k=k)


class _MultiRetriever:
    def __init__(self, retrievers, k: int = 5):
        self._retrievers = retrievers
        self._k = k

    def invoke(self, query: str):
        seen, docs = set(), []
        for r in self._retrievers:
            try:
                for doc in r.invoke(query):
                    sig = doc.page_content[:120]
                    if sig not in seen:
                        seen.add(sig)
                        docs.append(doc)
            except Exception as e:
                logger.warning(f"[MultiRetriever] retriever failed: {e}")
        return docs[: self._k * len(self._retrievers)]


def _build_in_memory(pdf_path: str, k: int = 5):
    """In-memory fallback when persistence isn't reachable."""
    try:
        p = Path(pdf_path)
        if not p.exists():
            return None
        splits = _load_pdf_splits(pdf_path)
        if not splits:
            return None
        embeddings = _get_embeddings()

        try:
            from langchain_chroma import Chroma
        except ImportError:
            from langchain_community.vectorstores import Chroma
        vs = Chroma.from_documents(splits, embeddings)
        return vs.as_retriever(search_kwargs={"k": k})
    except Exception as e:
        logger.error(f"[EmbeddingStore] In-memory fallback failed for {pdf_path}: {e}")
        return None
