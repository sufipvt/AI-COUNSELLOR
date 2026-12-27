import chromadb

from pathlib import Path
from functools import lru_cache

from langchain_core.documents import Document
from langchain_community.retrievers import BM25Retriever


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "chroma_db"

COLLECTION_NAME = "brightpath_documents"


def load_corpus():
    """Load document chunks from ChromaDB."""

    client = chromadb.PersistentClient(
        path=str(DB_PATH)
    )

    collection = client.get_collection(
        name=COLLECTION_NAME
    )

    data = collection.get(
        include=["documents", "metadatas"]
    )

    documents = []

    for content, metadata in zip(
        data["documents"],
        data["metadatas"]
    ):
        documents.append(
            Document(
                page_content=content,
                metadata=metadata or {}
            )
        )

    return documents


@lru_cache(maxsize=1)
def build_bm25_retriever():
    """Build and cache the LangChain BM25 retriever."""

    documents = load_corpus()

    if not documents:
        raise ValueError("No documents found in ChromaDB.")

    retriever = BM25Retriever.from_documents(
        documents,
        k=10
    )

    return retriever


def retrieve_bm25(question):
    """Retrieve relevant chunks using BM25."""

    retriever = build_bm25_retriever()

    return retriever.invoke(question)