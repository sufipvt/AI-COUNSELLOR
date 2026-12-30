"""
Build the ChromaDB index of the official documents in data/documents/.

    python -m rag.build_index          build only when the index is missing or empty
    python -m rag.build_index --force  rebuild from scratch (after adding or changing PDFs)
"""

import sys

import chromadb

from rag.chunk_documents import chunk_documents
from rag.embeddings import generate_embeddings
from rag.load_documents import load_documents
from rag.vector_store import DB_PATH, reset_collection, store_chunks

COLLECTION_NAME = "brightpath_documents"


def index_exists():
    try:
        client = chromadb.PersistentClient(path=str(DB_PATH))
        return client.get_collection(name=COLLECTION_NAME).count() > 0
    except Exception:
        return False


def build(force=False):
    if not force and index_exists():
        print("Document index already exists. Skipping build.")
        return

    pages = load_documents()
    chunks = chunk_documents(pages)
    print(f"Embedding {len(chunks)} chunks...")

    reset_collection()

    batch = 200
    for start in range(0, len(chunks), batch):
        part = chunks[start:start + batch]
        store_chunks(part, generate_embeddings(part))
        print(f"Stored {min(start + batch, len(chunks))}/{len(chunks)}")

    print("Document index built.")


if __name__ == "__main__":
    build(force="--force" in sys.argv)
