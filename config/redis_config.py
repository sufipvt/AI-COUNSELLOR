import os
import redis
from dotenv import load_dotenv

load_dotenv()

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_DB = int(os.getenv("REDIS_DB", 0))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None


def get_redis_client():
    client = redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        db=REDIS_DB,
        password=REDIS_PASSWORD,
        decode_responses=False,
        socket_timeout=5,
        socket_connect_timeout=5
    )

    client.ping()
    return client


if __name__ == "__main__":
    client = get_redis_client()
    print("Redis Connected:", client.ping())
    print("Redis Version:", client.info("server")["redis_version"])