import os

import chromadb
from sentence_transformers import SentenceTransformer

from ingestion.chunker import chunk_text

_model_cache: dict[str, SentenceTransformer] = {}


def _get_embedding_model() -> SentenceTransformer:
    model_name = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    if model_name not in _model_cache:
        _model_cache[model_name] = SentenceTransformer(model_name)
    return _model_cache[model_name]


def _get_chroma_client() -> chromadb.PersistentClient:
    chroma_path = os.getenv("CHROMA_PATH", "./chroma_store")
    return chromadb.PersistentClient(path=chroma_path)


def embed_document(document_id: int, text: str) -> int:
    """Chunk and embed document text into a per-document ChromaDB collection.

    Returns the number of chunks stored.
    Idempotent — skips if the collection already has content.
    """
    client = _get_chroma_client()
    collection_name = f"doc_{document_id}"

    # Idempotency: skip if collection already contains data
    try:
        existing = client.get_collection(collection_name)
        if existing.count() > 0:
            return existing.count()
    except Exception:
        pass

    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"document_id": str(document_id)},
    )

    chunks = chunk_text(text)
    if not chunks:
        return 0

    model = _get_embedding_model()
    embeddings = model.encode(chunks, show_progress_bar=False).tolist()
    ids = [f"{document_id}_{i}" for i in range(len(chunks))]

    collection.add(
        ids=ids,
        embeddings=embeddings,
        documents=chunks,
        metadatas=[
            {"chunk_index": i, "document_id": str(document_id)}
            for i in range(len(chunks))
        ],
    )
    return len(chunks)


def delete_document_embeddings(document_id: int):
    """Remove the ChromaDB collection for a document."""
    client = _get_chroma_client()
    try:
        client.delete_collection(f"doc_{document_id}")
    except Exception:
        pass
