from functools import lru_cache

from langchain_community.cross_encoders import HuggingFaceCrossEncoder


MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# Provisional threshold.
# We will recalibrate this after ingesting all 7 PDFs and testing
# answerable and unanswerable questions.
RELEVANCE_THRESHOLD = 0.0


@lru_cache(maxsize=1)
def build_reranker():
    """Load and cache the cross-encoder model."""

    return HuggingFaceCrossEncoder(
        model_name=MODEL_NAME
    )


def rerank_documents(question, documents):
    """
    Score retrieved documents using a cross-encoder.

    Returns:
        List of (Document, relevance_score) tuples,
        sorted from highest to lowest relevance.
    """

    if not documents:
        return []

    reranker = build_reranker()

    pairs = [
        (question, doc.page_content)
        for doc in documents
    ]

    scores = reranker.score(pairs)

    scored_documents = [
        (doc, float(score))
        for doc, score in zip(documents, scores)
    ]

    scored_documents.sort(
        key=lambda item: item[1],
        reverse=True
    )

    return scored_documents[:5]


def check_relevance(reranked_documents):
    """
    Reject retrieval when the highest relevance score
    is below the configured threshold.
    """

    if not reranked_documents:
        return False

    top_score = reranked_documents[0][1]

    return top_score >= RELEVANCE_THRESHOLD