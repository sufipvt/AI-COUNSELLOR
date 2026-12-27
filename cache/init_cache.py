from config.redis_config import get_redis_client

from cache.faq.faq_cache import (
    create_faq_index,
    index_faqs,
    KEY_PREFIX as FAQ_KEY_PREFIX
)

from cache.dynamic.dynamic_cache import create_dynamic_index


def initialize_caches():
    print("Initializing Bright Path caches...")

    client = get_redis_client()

    # 1. Initialize FAQ vector index
    create_faq_index(client)

    # 2. Index verified FAQs only when the cache is empty
    existing_faqs = next(
        client.scan_iter(match=f"{FAQ_KEY_PREFIX}*"),
        None
    )

    if existing_faqs is None:
        print("FAQ cache is empty. Indexing verified FAQs...")
        index_faqs(client)
    else:
        print("FAQ records already exist. Skipping FAQ indexing.")

    # 3. Initialize dynamic vector index
    create_dynamic_index(client)

    print("Bright Path caches initialized successfully.")

    return client