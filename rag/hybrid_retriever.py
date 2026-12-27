from functools import lru_cache

from langchain_classic.retrievers import EnsembleRetriever
from langchain_chroma import Chroma

from rag.retriever import embedding_model, DB_PATH
from rag.bm25_retriever import build_bm25_retriever
from rag.reranker import rerank_documents


@lru_cache(maxsize=1)
def build_hybrid_retriever():
    """Build and cache the hybrid retriever."""

    # Vector retrieval
    vector_store = Chroma(
        collection_name="brightpath_documents",
        persist_directory=str(DB_PATH),
        embedding_function=embedding_model
    )

    vector_retriever = vector_store.as_retriever(
        search_kwargs={"k": 10}
    )

    # BM25 retrieval
    bm25_retriever = build_bm25_retriever()

    # Combine using Reciprocal Rank Fusion
    hybrid_retriever = EnsembleRetriever(
        retrievers=[
            vector_retriever,
            bm25_retriever
        ],
        weights=[0.5, 0.5],
        c=60
    )

    return hybrid_retriever


def retrieve_hybrid(question):
    """Retrieve documents using vector + BM25 + RRF."""

    retriever = build_hybrid_retriever()

    return retriever.invoke(question)


def retrieve_and_rerank(question):
    """Hybrid retrieval followed by cross-encoder reranking."""

    # Stage 1: Vector + BM25 + RRF
    documents = retrieve_hybrid(question)

    # Stage 2: Cross-encoder reranking
    reranked_documents = rerank_documents(
        question,
        documents
    )

    return reranked_documents