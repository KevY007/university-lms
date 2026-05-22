"""
Persistent per-file ChromaDB embedding store.

Each uploaded PDF gets its own Chroma collection saved to:
    data/embeddings/file_<upload_id>/

Shared singleton embeddings model so it is loaded only once per process.
"""
import os
import logging
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

# ── Config ────────────────────────────────────────────────────────────────────

EMBED_BASE = Path(os.environ.get("EMBED_BASE_DIR", "data/embeddings"))
EMBED_MODEL = "sentence-transformers/all-mpnet-base-v2"

# ── Singleton embeddings ──────────────────────────────────────────────────────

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


# ── Directory helpers ─────────────────────────────────────────────────────────

def get_embed_dir(upload_id: int) -> Path:
    return EMBED_BASE / f"file_{upload_id}"


def collection_exists(upload_id: int) -> bool:
    d = get_embed_dir(upload_id)
    return d.exists() and any(d.iterdir())


# ── Build & save ──────────────────────────────────────────────────────────────

def build_and_save(upload_id: int, pdf_path: str) -> bool:
    """
    Build Chroma collection from pdf_path and persist to disk.
    Returns True on success, False on failure.
    Called as a background task after PDF upload.
    """
    try:
        from langchain_community.document_loaders import PyPDFLoader
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        try:
            from langchain_chroma import Chroma
        except ImportError:
            from langchain_community.vectorstores import Chroma

        p = Path(pdf_path)
        if not p.exists():
            logger.warning(f"[EmbeddingStore] PDF not found: {pdf_path}")
            return False

        embed_dir = get_embed_dir(upload_id)
        embed_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"[EmbeddingStore] Building embeddings for upload {upload_id} …")
        loader = PyPDFLoader(str(p))
        docs = loader.load()
        splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
        splits = splitter.split_documents(docs)

        if not splits:
            logger.warning(f"[EmbeddingStore] No text extracted from {pdf_path}")
            return False

        embeddings = _get_embeddings()
        Chroma.from_documents(
            documents=splits,
            embedding=embeddings,
            persist_directory=str(embed_dir),
        )
        logger.info(f"[EmbeddingStore] Saved {len(splits)} chunks for upload {upload_id} → {embed_dir}")
        return True

    except Exception as e:
        logger.error(f"[EmbeddingStore] Failed to build embeddings for upload {upload_id}: {e}")
        return False


# ── Load retriever ────────────────────────────────────────────────────────────

def load_retriever(upload_id: int, k: int = 5):
    """
    Load a retriever from the persisted collection for a single file.
    Returns None if collection doesn't exist.
    """
    if not collection_exists(upload_id):
        return None
    try:
        try:
            from langchain_chroma import Chroma
        except ImportError:
            from langchain_community.vectorstores import Chroma

        embed_dir = get_embed_dir(upload_id)
        embeddings = _get_embeddings()
        vs = Chroma(persist_directory=str(embed_dir), embedding_function=embeddings)
        return vs.as_retriever(search_kwargs={"k": k})
    except Exception as e:
        logger.error(f"[EmbeddingStore] Failed to load retriever for upload {upload_id}: {e}")
        return None


def load_retriever_or_build(upload_id: int, pdf_path: str, k: int = 6):
    """
    Load from disk if exists; otherwise build in-memory and also save to disk.
    Use for quiz/assignment/exam generation where the specific file is selected.
    """
    if collection_exists(upload_id):
        r = load_retriever(upload_id, k=k)
        if r:
            logger.info(f"[EmbeddingStore] Using cached embeddings for upload {upload_id}")
            return r

    # Build and save for next time
    logger.info(f"[EmbeddingStore] No cache for upload {upload_id}, building now…")
    build_and_save(upload_id, pdf_path)
    r = load_retriever(upload_id, k=k)
    if r:
        return r

    # Final fallback: in-memory only (should rarely happen)
    return _build_in_memory(pdf_path, k=k)


def load_course_retriever(upload_ids_and_paths: List[tuple], k: int = 5):
    """
    Build a merged retriever from multiple files (for chatbot course context).
    upload_ids_and_paths: list of (upload_id, pdf_path) tuples.
    Missing collections are built and saved on first call.
    """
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
    """Simple multi-source retriever — merges results from multiple retrievers, deduplicates by content."""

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
        return docs[:self._k * len(self._retrievers)]


def _build_in_memory(pdf_path: str, k: int = 5):
    """Last-resort: build a transient in-memory retriever from a PDF."""
    try:
        from langchain_community.document_loaders import PyPDFLoader
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        try:
            from langchain_chroma import Chroma
        except ImportError:
            from langchain_community.vectorstores import Chroma

        p = Path(pdf_path)
        if not p.exists():
            return None
        loader = PyPDFLoader(str(p))
        docs = loader.load()
        splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
        splits = splitter.split_documents(docs)
        if not splits:
            return None
        embeddings = _get_embeddings()
        vs = Chroma.from_documents(splits, embeddings)
        return vs.as_retriever(search_kwargs={"k": k})
    except Exception as e:
        logger.error(f"[EmbeddingStore] In-memory fallback failed for {pdf_path}: {e}")
        return None
