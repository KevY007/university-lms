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
import threading
from pathlib import Path
from typing import List

logger = logging.getLogger(__name__)

EMBED_BASE = Path(os.environ.get("EMBED_BASE_DIR", "data/embeddings"))
EMBED_MODEL = "sentence-transformers/all-mpnet-base-v2"
USE_PGVECTOR = os.environ.get("USE_PGVECTOR", "false").lower() == "true"
PG_CONN = os.environ.get("DATABASE_URL", "")

_embeddings_instance = None

# One lock per upload: the upload's background index build and a chat's lazy build must not
# overlap, or a reader would see a half-written store and find nothing.
_build_locks: dict = {}
_build_locks_guard = threading.Lock()


def _build_lock(upload_id: int) -> threading.RLock:
    with _build_locks_guard:
        lock = _build_locks.get(upload_id)
        if lock is None:
            lock = _build_locks[upload_id] = threading.RLock()
        return lock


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


_engine = None


def _get_engine():
    """One shared SQLAlchemy engine for existence checks (not one per call)."""
    global _engine
    if _engine is None:
        from sqlalchemy import create_engine
        _engine = create_engine(_pg_connection_string(), pool_pre_ping=True)
    return _engine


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
            from sqlalchemy import text
            engine = _get_engine()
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


def delete_embeddings(upload_id: int) -> None:
    """Remove an upload's vector index (best effort; used when an institution is deleted)."""
    try:
        if USE_PGVECTOR:
            from sqlalchemy import text

            with _get_engine().begin() as conn:
                conn.execute(
                    text("DELETE FROM langchain_pg_collection WHERE name = :n"),
                    {"n": _collection_name(upload_id)},
                )
        else:
            import shutil

            shutil.rmtree(get_embed_dir(upload_id), ignore_errors=True)
    except Exception as e:  # never block a deletion on index cleanup
        logger.warning("[EmbeddingStore] could not delete embeddings for upload %s: %s", upload_id, e)


def _load_pdf_splits(pdf_path: str, upload_id: int | None = None, file_name: str | None = None):
    """Load a PDF into overlapping chunks tagged with their source (file name + page)."""
    from langchain_community.document_loaders import PyPDFLoader
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    loader = PyPDFLoader(pdf_path)
    docs = loader.load()
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
    splits = splitter.split_documents(docs)
    for d in splits:
        d.metadata["upload_id"] = upload_id
        d.metadata["file_name"] = file_name or Path(pdf_path).name
        if "page" in d.metadata:
            d.metadata["page_number"] = int(d.metadata["page"]) + 1
    return splits


def build_and_save(upload_id: int, pdf_path: str, file_name: str | None = None) -> bool:
    """Build vector store from PDF and persist (serialised per upload)."""
    with _build_lock(upload_id):
        return _build_and_save(upload_id, pdf_path, file_name)


def _build_and_save(upload_id: int, pdf_path: str, file_name: str | None = None) -> bool:
    try:
        p = Path(pdf_path)
        if not p.exists():
            logger.warning(f"[EmbeddingStore] PDF not found: {pdf_path}")
            return False

        splits = _load_pdf_splits(pdf_path, upload_id, file_name)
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


class UploadRetriever:
    """Retriever over one uploaded file. Tags every returned chunk with its source,
    so collections indexed before source metadata existed still cite correctly."""

    def __init__(self, vectorstore, upload_id: int | None, file_name: str | None, k: int = 5):
        self._vs = vectorstore
        self.upload_id = upload_id
        self.file_name = file_name
        self.k = k

    def _tag(self, doc):
        md = doc.metadata
        if md.get("upload_id") is None:
            md["upload_id"] = self.upload_id
        if not md.get("file_name"):
            md["file_name"] = self.file_name or Path(str(md.get("source", "document"))).name
        if "page_number" not in md and isinstance(md.get("page"), int):
            md["page_number"] = md["page"] + 1
        return doc

    def scored(self, query: str, k: int | None = None):
        """[(doc, distance)] with lower distance = more relevant."""
        pairs = self._vs.similarity_search_with_score(query, k=k or self.k)
        return [(self._tag(d), float(score)) for d, score in pairs]

    def invoke(self, query: str):
        return [d for d, _ in self.scored(query)]


class _MultiRetriever:
    """Merge several per-file retrievers and keep the globally best ``k`` chunks."""

    def __init__(self, retrievers, k: int = 5):
        self._retrievers = retrievers
        self._k = k

    def invoke(self, query: str):
        scored = []
        for r in self._retrievers:
            try:
                scored.extend(r.scored(query, k=self._k))
            except Exception as e:
                logger.warning(f"[MultiRetriever] retriever failed: {e}")
        scored.sort(key=lambda p: p[1])
        seen, docs = set(), []
        for doc, _ in scored:
            sig = (doc.metadata.get("upload_id"), doc.page_content[:120])
            if sig in seen:
                continue
            seen.add(sig)
            docs.append(doc)
            if len(docs) >= self._k:
                break
        return docs


def load_retriever(upload_id: int, k: int = 5, file_name: str | None = None):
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
            return UploadRetriever(vs, upload_id, file_name, k)

        try:
            from langchain_chroma import Chroma
        except ImportError:
            from langchain_community.vectorstores import Chroma
        embed_dir = get_embed_dir(upload_id)
        vs = Chroma(persist_directory=str(embed_dir), embedding_function=embeddings)
        return UploadRetriever(vs, upload_id, file_name, k)
    except Exception as e:
        logger.error(f"[EmbeddingStore] Failed to load retriever for upload {upload_id}: {e}")
        return None


def load_retriever_or_build(upload_id: int, pdf_path: str, k: int = 6, file_name: str | None = None):
    # Waits here if the upload's background build is still running.
    with _build_lock(upload_id):
        if collection_exists(upload_id):
            r = load_retriever(upload_id, k=k, file_name=file_name)
            if r:
                logger.info(f"[EmbeddingStore] Using cached embeddings for upload {upload_id}")
                return r

        logger.info(f"[EmbeddingStore] No cache for upload {upload_id}, building now…")
        build_and_save(upload_id, pdf_path, file_name)
        r = load_retriever(upload_id, k=k, file_name=file_name)
        if r:
            return r
    return _build_in_memory(pdf_path, k=k, upload_id=upload_id, file_name=file_name)


def load_course_retriever(upload_ids_and_paths: List[tuple], k: int = 5):
    """``upload_ids_and_paths`` items are ``(upload_id, pdf_path)`` or ``(upload_id, pdf_path, file_name)``."""
    retrievers = []
    for item in upload_ids_and_paths:
        uid, pdf_path = item[0], item[1]
        name = item[2] if len(item) > 2 else None
        r = load_retriever_or_build(uid, pdf_path, k=k, file_name=name)
        if r:
            retrievers.append(r)

    if not retrievers:
        return None
    if len(retrievers) == 1:
        return retrievers[0]
    return _MultiRetriever(retrievers, k=k)


def source_info(doc, snippet_chars: int = 220) -> dict:
    """Citation info for a retrieved chunk."""
    md = doc.metadata or {}
    return {
        "upload_id": md.get("upload_id"),
        "file_name": md.get("file_name") or "course material",
        "page": md.get("page_number"),
        "snippet": " ".join(doc.page_content.split())[:snippet_chars],
    }


def _build_in_memory(pdf_path: str, k: int = 5, upload_id: int | None = None, file_name: str | None = None):
    """In-memory fallback when persistence isn't reachable."""
    try:
        p = Path(pdf_path)
        if not p.exists():
            return None
        splits = _load_pdf_splits(pdf_path, upload_id, file_name)
        if not splits:
            return None
        embeddings = _get_embeddings()

        try:
            from langchain_chroma import Chroma
        except ImportError:
            from langchain_community.vectorstores import Chroma
        vs = Chroma.from_documents(splits, embeddings)
        return UploadRetriever(vs, upload_id, file_name, k)
    except Exception as e:
        logger.error(f"[EmbeddingStore] In-memory fallback failed for {pdf_path}: {e}")
        return None
