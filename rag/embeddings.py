from functools import lru_cache
from langchain_huggingface import HuggingFaceEmbeddings


@lru_cache(maxsize=1)
def get_embedding_model():

    return HuggingFaceEmbeddings(
        model_name="BAAI/bge-small-en-v1.5"
    )


def generate_embeddings(chunks):

    embedding_model = get_embedding_model()

    texts = [
        chunk["page_content"]
        for chunk in chunks
    ]

    embeddings = embedding_model.embed_documents(texts)

    return embeddings