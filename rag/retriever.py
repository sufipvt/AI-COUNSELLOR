from pathlib import Path

from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "chroma_db"

embedding_model = HuggingFaceEmbeddings(
    model_name="BAAI/bge-small-en-v1.5"
)


def retrieve_documents(question):

    vector_store = Chroma(
        collection_name="brightpath_documents",
        persist_directory=str(DB_PATH),
        embedding_function=embedding_model
    )

    results = vector_store.similarity_search_with_score(
        question,
        k=5
    )

    for doc, score in results:

        print("\nDistance:", round(score, 4))
        print("Source:", doc.metadata.get("source"))
        print("Page:", doc.metadata.get("page"))
        print("Category:", doc.metadata.get("category"))
        print("Content:", doc.page_content[:300])

    return [doc for doc, score in results]