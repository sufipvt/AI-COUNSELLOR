import numpy as np

from sentence_transformers import SentenceTransformer
from redis.commands.search.field import TagField, TextField, VectorField
from redis.commands.search.index_definition import IndexDefinition, IndexType
from redis.commands.search.query import Query
from redis.exceptions import ResponseError

from config.redis_config import get_redis_client
from cache.faq.faq_loader import load_faqs


# Configuration
INDEX_NAME = "brightpath_faq_idx"
KEY_PREFIX = "brightpath:faq:"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
VECTOR_DIM = 384

_model = None


# 1. Load embedding model
def get_embedding_model():
    global _model

    if _model is None:
        print("Loading embedding model...")
        _model = SentenceTransformer(MODEL_NAME)

    return _model


# 2. Generate embeddings
def generate_embedding(text):
    model = get_embedding_model()

    embedding = model.encode(
        text,
        normalize_embeddings=True
    )

    return np.asarray(embedding, dtype=np.float32)


# 3. Create Redis vector index
def create_faq_index(client):

    schema = [
        TagField("faq_id"),
        TagField("category"),
        TextField("question"),
        TextField("answer"),
        VectorField(
            "embedding",
            "HNSW",
            {
                "TYPE": "FLOAT32",
                "DIM": VECTOR_DIM,
                "DISTANCE_METRIC": "COSINE"
            }
        )
    ]

    try:
        client.ft(INDEX_NAME).info()
        print("FAQ index already exists.")

    except ResponseError as error:
        if "unknown index name" not in str(error).lower():
            raise

        definition = IndexDefinition(
            prefix=[KEY_PREFIX],
            index_type=IndexType.HASH
        )

        client.ft(INDEX_NAME).create_index(
            schema,
            definition=definition
        )

        print("FAQ vector index created.")


# 4. Select eligible FAQs and store embeddings
def index_faqs(client):

    faqs = load_faqs()

    eligible_faqs = [
        faq for faq in faqs
        if (
            faq.get("verification_status") == "VERIFIED"
            and faq.get("faq_type") == "GENERAL_STATIC"
            and faq.get("cache_disposition") == "STATIC_FAQ_CACHE"
        )
    ]

    print("Total FAQs:", len(faqs))
    print("Eligible FAQs:", len(eligible_faqs))

    pipeline = client.pipeline(transaction=False)

    count = 0

    for faq in eligible_faqs:

        questions = [
            faq["question"],
            *faq.get("alternative_questions", [])
        ]

        for position, question in enumerate(questions):

            embedding = generate_embedding(question)

            key = f"{KEY_PREFIX}{faq['faq_id']}:{position}"

            pipeline.hset(
                key,
                mapping={
                    "faq_id": faq["faq_id"],
                    "category": faq["category"],
                    "question": question,
                    "answer": faq["answer"],
                    "embedding": embedding.tobytes()
                }
            )

            count += 1

    pipeline.execute()

    print("FAQ question variants stored:", count)


# 5. Search similar FAQs
def search_faqs(question, top_k=3):

    client = get_redis_client()

    embedding = generate_embedding(question)

    search_query = (
        Query("*=>[KNN $K @embedding $VECTOR AS distance]")
        .sort_by("distance")
        .return_fields(
            "faq_id",
            "question",
            "answer",
            "category",
            "distance"
        )
        .paging(0, top_k * 4)
        .dialect(2)
    )

    results = client.ft(INDEX_NAME).search(
        search_query,
        query_params={
            "K": top_k * 4,
            "VECTOR": embedding.tobytes()
        }
    )

    matches = []
    seen_faqs = set()

    for document in results.docs:

        if document.faq_id in seen_faqs:
            continue

        seen_faqs.add(document.faq_id)

        matches.append({
            "faq_id": document.faq_id,
            "question": document.question,
            "answer": document.answer,
            "category": document.category,
            "distance": float(document.distance)
        })

        if len(matches) == top_k:
            break

    return matches

FAQ_SIMILARITY_THRESHOLD = 0.20
def get_faq_answer(question):

    results = search_faqs(question, top_k=1)

    if not results:
        return {
            "cache_hit": False,
            "answer": None,
            "reason": "NO_MATCH"
        }

    best_match = results[0]

    distance = best_match["distance"]

    if distance > FAQ_SIMILARITY_THRESHOLD:
        return {
            "cache_hit": False,
            "answer": None,
            "reason": "LOW_SIMILARITY",
            "distance": distance
        }

    return {
        "cache_hit": True,
        "answer": best_match["answer"],
        "faq_id": best_match["faq_id"],
        "distance": distance
    }


# 6. Run indexing and retrieval test
def test_faq_cache():

    questions = [
        "What does MBBS abroad mean?",
        "What is the difference between MBBS in India and abroad?",
        "What is the weather in Dubai?",
        "Who won the cricket match yesterday?",
        "How much does studying medicine abroad cost?"
    ]

    for question in questions:

        result = get_faq_answer(question)

        print("\nQuestion:", question)
        print("Cache Hit:", result["cache_hit"])
        print("Reason:", result["reason"] if not result["cache_hit"] else "MATCH")
        print("Distance:", result.get("distance"))

        if result["cache_hit"]:
            print("FAQ ID:", result["faq_id"])
            print("Answer:", result["answer"])
if __name__ == "__main__":
    test_faq_cache()