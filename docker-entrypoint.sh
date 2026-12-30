#!/bin/sh
# Build the document index on first start (it lives in the chroma_db volume), then serve.
set -e
python -m rag.build_index || echo "Document index build failed; rules questions will go to a counsellor."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'
