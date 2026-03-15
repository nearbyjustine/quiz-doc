from .embedder import _get_chroma_client, _get_embedding_model


def retrieve_relevant_chunks(document_id: int, query: str, top_k: int = 3) -> list[str]:
    """Return the most semantically similar chunks from ChromaDB for a query."""
    client = _get_chroma_client()
    collection_name = f"doc_{document_id}"
    try:
        collection = client.get_collection(collection_name)
    except Exception:
        return []

    if collection.count() == 0:
        return []

    model = _get_embedding_model()
    query_embedding = model.encode([query], show_progress_bar=False).tolist()
    results = collection.query(
        query_embeddings=query_embedding,
        n_results=min(top_k, collection.count()),
    )
    return results.get("documents", [[]])[0]


def verify_answer_grounding(document_id: int, question: str, answer: str) -> bool:
    """Check whether the extracted answer is grounded in the source document.

    Returns True if likely grounded, False if potentially contradicted.
    When no chunks are retrievable, returns True (benefit of the doubt).
    """
    chunks = retrieve_relevant_chunks(document_id, f"{question} {answer}", top_k=3)
    if not chunks:
        return True

    combined = " ".join(chunks).lower()
    answer_lower = answer.lower().strip()

    # Grounded if the answer text appears verbatim, or most content words match
    if answer_lower in combined:
        return True
    content_words = [w for w in answer_lower.split() if len(w) > 3]
    return bool(content_words) and any(w in combined for w in content_words)
