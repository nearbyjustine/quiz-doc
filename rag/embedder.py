import os

import chromadb
from openai import OpenAI

from ingestion.chunker import chunk_text


def _get_openrouter_client() -> OpenAI:
    # OpenRouter is OpenAI-API-compatible; point the client at their base URL.
    return OpenAI(
        api_key=os.getenv("OPENROUTER_API_KEY"),
        base_url="https://openrouter.ai/api/v1",
    )


def _get_chroma_client() -> chromadb.PersistentClient:
    chroma_path = os.getenv("CHROMA_PATH", "./chroma_store")
    return chromadb.PersistentClient(path=chroma_path)


def _get_embeddings(texts: list[str]) -> list[list[float]]:
    """Generate embeddings via OpenRouter using a low-cost embedding model."""
    client = _get_openrouter_client()
    model = os.getenv("OPENROUTER_EMBEDDING_MODEL", "openai/text-embedding-3-small")
    response = client.embeddings.create(input=texts, model=model)
    return [item.embedding for item in response.data]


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

    embeddings = _get_embeddings(chunks)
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
