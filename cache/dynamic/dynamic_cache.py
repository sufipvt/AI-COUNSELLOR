
import re
import time
import uuid
import numpy as np

from sentence_transformers import SentenceTransformer

from redis.commands.search.field import (
    TagField,
    TextField,
    NumericField,
    VectorField
)

from redis.commands.search.index_definition import (
    IndexDefinition,
    IndexType
)

from redis.commands.search.query import Query
from redis.exceptions import ResponseError

from config.redis_config import get_redis_client


# =====================================================
# CONFIGURATION
# =====================================================

INDEX_NAME = "brightpath_dynamic_idx"
KEY_PREFIX = "brightpath:dynamic:"

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
VECTOR_DIM = 384

DEFAULT_TTL = 3600

VALID_CATEGORIES = {
    "FEES",
    "SEATS",
    "RANKING",
    "RECOGNITION",
    "GENERAL"
}

_model = None


# =====================================================
# 1. LOAD EMBEDDING MODEL
# =====================================================

def get_embedding_model():

    global _model

    if _model is None:
        print("Loading embedding model...")
        _model = SentenceTransformer(MODEL_NAME)

    return _model


# =====================================================
# 2. GENERATE EMBEDDING
# =====================================================

def generate_embedding(text):

    model = get_embedding_model()

    embedding = model.encode(
        text,
        normalize_embeddings=True
    )

    return np.asarray(embedding, dtype=np.float32)


# =====================================================
# 3. CREATE REDIS VECTOR INDEX
# =====================================================

def create_dynamic_index(client):

    schema = [
        TagField("college_id"),
        TagField("data_category"),

        TextField("question"),
        TextField("answer"),
        TextField("source"),

        NumericField("created_at"),
        NumericField("expires_at"),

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
        print("Dynamic index already exists.")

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

        print("Dynamic vector index created.")


# =====================================================
# 4. REBUILD INDEX WHEN SCHEMA CHANGES
# =====================================================

def rebuild_dynamic_index(client):

    try:
        client.ft(INDEX_NAME).dropindex()
        print("Old dynamic index dropped.")

    except ResponseError as error:

        if "unknown index name" not in str(error).lower():
            raise

    create_dynamic_index(client)


# =====================================================
# 5. STORE DYNAMIC INFORMATION
# =====================================================

def store_dynamic_data(
    question,
    answer,
    college_id,
    data_category,
    source,
    ttl=DEFAULT_TTL
):

    if ttl <= 0:
        raise ValueError("TTL must be greater than zero.")

    data_category = data_category.upper()

    if data_category not in VALID_CATEGORIES:
        raise ValueError(
            f"Invalid category: {data_category}"
        )

    if not all([question, answer, college_id, source]):
        raise ValueError(
            "Question, answer, college_id and source are required."
        )

    client = get_redis_client()

    embedding = generate_embedding(question)

    now = int(time.time())
    expires_at = now + ttl

    record_id = str(uuid.uuid4())
    key = f"{KEY_PREFIX}{record_id}"

    client.hset(
        key,
        mapping={
            "college_id": college_id,
            "data_category": data_category,
            "question": question,
            "answer": answer,
            "source": source,
            "created_at": now,
            "expires_at": expires_at,
            "embedding": embedding.tobytes()
        }
    )

    client.expire(key, ttl)

    print("Dynamic data stored:", record_id)

    return record_id


# =====================================================
# 6. SEARCH DYNAMIC CACHE
# =====================================================

def escape_tag(value):
    """Escape a TAG value for a RediSearch query (college slugs contain hyphens)."""
    return re.sub(r"([^A-Za-z0-9_])", r"\\\1", str(value))


def search_dynamic_data(
    question,
    college_id,
    data_category,
    top_k=3
):

    data_category = data_category.upper()

    if data_category not in VALID_CATEGORIES:
        raise ValueError(
            f"Invalid category: {data_category}"
        )

    client = get_redis_client()

    embedding = generate_embedding(question)

    search_query = (
    Query(
        f"(@college_id:{{{escape_tag(college_id)}}} "
        f"@data_category:{{{data_category}}})"
        "=>[KNN $K @embedding $VECTOR AS distance]"
    
    )
    .sort_by("distance")
    .return_fields(
        "college_id",
        "data_category",
        "question",
        "answer",
        "source",
        "created_at",
        "expires_at",
        "distance"
    )
    .paging(0, top_k)
    .dialect(2)
)

    results = client.ft(INDEX_NAME).search(
        search_query,
        query_params={
            "K": top_k,
            "VECTOR": embedding.tobytes()
        }
    )

    now = int(time.time())

    matches = []

    for document in results.docs:

        if int(document.expires_at) <= now:
            continue

        matches.append({

            "college_id": document.college_id,

            "data_category": document.data_category,

            "question": document.question,

            "answer": document.answer,

            "source": document.source,

            "created_at": int(document.created_at),

            "expires_at": int(document.expires_at),

            "distance": float(document.distance)

        })

    return matches


# =====================================================
# 7. DYNAMIC CACHE HIT / MISS
# =====================================================

def get_dynamic_answer(
    question,
    college_id,
    data_category,
    threshold=0.20
):

    results = search_dynamic_data(
        question=question,
        college_id=college_id,
        data_category=data_category,
        top_k=1
    )

    if not results:

        return {
            "cache_hit": False,
            "answer": None,
            "reason": "NO_MATCH"
        }

    best_match = results[0]

    if best_match["distance"] > threshold:

        return {
            "cache_hit": False,
            "answer": None,
            "reason": "LOW_SIMILARITY",
            "distance": best_match["distance"]
        }

    return {

        "cache_hit": True,

        "answer": best_match["answer"],

        "source": best_match["source"],

        "college_id": best_match["college_id"],

        "data_category": best_match["data_category"],

        "created_at": best_match["created_at"],

        "expires_at": best_match["expires_at"],

        "distance": best_match["distance"]

    }


# =====================================================
# 8. TEST DYNAMIC CACHE
# =====================================================

def main():

    client = get_redis_client()

    print("Connected to Redis.")

    # Rebuild only when migrating from the old schema.
    rebuild_dynamic_index(client)

    # Simulated college API response for testing only.
    store_dynamic_data(
        question="What is the annual tuition fee?",
        answer="The simulated annual tuition fee is USD 5,000.",
        college_id="test_college_001",
        data_category="FEES",
        source="SIMULATED_API",
        ttl=3600
    )

    test_questions = [

        "What is the annual tuition fee?",

        "How much is the yearly tuition?",

        "What is the weather in Dubai?"

    ]

    for question in test_questions:

        print("\n" + "=" * 50)

        print("Question:", question)

        result = get_dynamic_answer(
            question=question,
            college_id="test_college_001",
            data_category="FEES"
        )

        print("Cache Hit:", result["cache_hit"])

        print("Reason:", result.get("reason", "MATCH"))

        print("Distance:", result.get("distance"))

        if result["cache_hit"]:

            print("Answer:", result["answer"])

            print("Source:", result["source"])

            print("Category:", result["data_category"])


if __name__ == "__main__":
    main()
