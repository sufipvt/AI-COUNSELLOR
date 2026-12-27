import chromadb
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DB_PATH = PROJECT_ROOT / "chroma_db"
def reset_collection():

    client = chromadb.PersistentClient(
        path=str(DB_PATH)
    )

    try:
        client.delete_collection(
            name="brightpath_documents"
        )
        print("Old collection deleted.")

    except Exception as error:
        if "does not exist" not in str(error).lower():
            raise

        print("No existing collection found.")

    collection = client.create_collection(
        name="brightpath_documents"
    )

    print("New collection created.")

    return collection

def store_chunks(chunks, embeddings):

    if len(chunks) != len(embeddings):
        raise ValueError(
            "Number of chunks and embeddings must match."
        )

    client = chromadb.PersistentClient(
        path=str(DB_PATH)
    )

    collection = client.get_or_create_collection(
        name="brightpath_documents"
    )

    documents = [
        chunk["page_content"] for chunk in chunks
    ]

    metadatas = [
        chunk["metadata"] for chunk in chunks
    ]

    ids = [
        chunk["id"] for chunk in chunks
    ]

    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas
    )

    return collection