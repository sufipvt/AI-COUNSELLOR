# BrightPath AI Counsellor

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) ![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=flat-square&logo=langchain&logoColor=white) ![LangChain](https://img.shields.io/badge/LangChain-1C3C3C?style=flat-square&logo=langchain&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white) ![ChromaDB](https://img.shields.io/badge/ChromaDB-orange?style=flat-square) ![Redis](https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white)

BrightPath AI Counsellor is a FastAPI-based assistant for MBBS admissions and counselling questions. It routes queries, retrieves relevant information from a document knowledge base or simulated college data, and generates evidence-oriented answers with Groq-hosted language models.

> **Project context:** This AI Counsellor was developed for the [MBBSPathfinder](https://mbbspathfinder.com/) medical admissions platform at Click72. BrightPath is the parent company name, which is why it appears in the code. The chatbot is in testing: college questions use the live website API, and the chat window can be loaded on the website for testers only (see "Website integration").

## Contributions

This is a team project. Sufiyan Rizvi co-developed it as an AI Developer Intern at Click72 (from September 2026), with hands-on work on:

- The Python counselling chatbot and its LangGraph question routing
- The hybrid RAG pipeline: ChromaDB vector search, BM25 and cross-encoder reranking
- Retrieval from official NMC, NEET and MCC documents
- Evidence-grounded answers, with handoff to a human counsellor when no evidence is found
- The FastAPI service, Redis semantic caching and Docker Compose setup

**Related but separate work:** the wider MBBSPathfinder platform (website and backend) is a different team project and is not part of this repository. Sufiyan's work there was collaborative: AI-related integration, the application workflow, and understanding how the AI system fits the existing backend architecture.

## Features

- Routes questions into general FAQ, college data, rules/document, handoff, and off-topic categories.
- Uses verified general FAQ records from Redis as a semantic cache.
- Retrieves college data through a simulated API and caches dynamic answers in Redis.
- Searches official documents with a hybrid vector and BM25 retriever.
- Reranks retrieved documents with a cross-encoder before answer generation.
- Provides FastAPI endpoints for health checks and chat requests.
- Supports local execution and Docker Compose deployment.

## Technology Stack

- Python 3.12
- FastAPI and Uvicorn
- Pydantic
- LangGraph and LangChain
- Groq
- ChromaDB
- Hugging Face sentence-transformers
- rank-bm25
- PyMuPDF
- Redis Stack
- Docker and Docker Compose

## Architecture Overview

```mermaid
flowchart TD
    Q[POST /chat] --> C[clean_question] --> R{route}
    R -- general --> F{FAQ cache<br/>Redis}
    R -- data --> T[fetch_tools<br/>simulated college data]
    R -- rules --> D[fetch_docs<br/>ChromaDB + BM25 + reranker]
    R -- handoff --> H[Counsellor handoff]
    R -- off topic --> O[Polite redirect]
    F -- hit --> W[write_answer]
    F -- miss --> D
    T --> E{check_evidence}
    D --> E
    E -- found --> W
    E -- not found --> H
```

### LangGraph Workflow

The graph starts at `clean_question`, then passes the question to `route`. Routing may lead to:

- `faq_cache` for general questions
- `fetch_tools` for college data questions
- `fetch_docs` for rules and regulatory questions
- `counsellor_handoff` for personalised counselling
- `off_topic` for unrelated questions

FAQ cache hits proceed directly to the answer. College and document retrieval flows pass through `check_evidence`; insufficient evidence produces a counsellor handoff. Generated answers are returned by `write_answer`.

### RAG Implementation

The RAG knowledge base is built from PDFs in `data/documents/`. Documents are loaded and split into overlapping chunks, embedded, and persisted in local ChromaDB storage.

Retrieval combines:

- ChromaDB vector retrieval
- BM25 keyword retrieval
- Reciprocal Rank Fusion
- Cross-encoder reranking

The answer-generation step receives the retrieved context and current question. The reranker currently uses a provisional relevance threshold.

### Redis Caching

Redis Stack is used for two cache types:

- A static FAQ vector index populated from `cache/faq/faq_database.json`
- A dynamic college-data vector index with a 3600-second default TTL

Redis is initialized at FastAPI startup. Docker Compose exposes Redis on host port `6380` and the API on port `8000`.

## Project Structure

```text
app/
  main.py          FastAPI application
  graph.py         LangGraph workflow
  nodes.py         Graph nodes
  state.py         Pydantic graph state
  llm.py           Groq model configuration
  prompts.py       Prompt definitions
  college_api.py   Simulated college API
cache/
  faq/             FAQ seed data and Redis FAQ cache
  dynamic/         Redis dynamic-data cache
config/
  redis_config.py  Redis connection configuration
rag/
  document loading, chunking, embeddings, retrieval and reranking
data/
  colleges.csv     Research data
  documents/       NMC, NEET and MCC source PDFs
docs/              Project and workflow documentation
evals/             Evaluation assets
mock_api/          Mock API notes
notebooks/         Development notebooks
```

## Installation

### Prerequisites

- Python 3.12
- Redis Stack, or Docker with Docker Compose
- A Groq API key

### Local Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt

Copy-Item .env.example .env
```

Set your Groq key and Redis settings in `.env`. Do not commit `.env`.

Start Redis separately, or use Docker Compose:

```powershell
docker compose up -d redis
```

Run the API:

```powershell
uvicorn app.main:app --reload
```

Open:

- API documentation: <http://127.0.0.1:8000/docs>
- Health endpoint: <http://127.0.0.1:8000/health>

Try the terminal interface:

```powershell
python ask.py
```

## Docker Compose

```powershell
docker compose up --build
```

This builds the API image and starts Redis Stack. The API reads `.env` and overrides Redis host and port for the Compose network.

## Environment Variables

| Variable | Required | Default | Purpose |
|---|---:|---|---|
| `GROQ_API_KEY` | Yes | None | Authentication for Groq model requests |
| `GROQ_MODEL` | Yes | `openai/gpt-oss-20b` | Groq model identifier |
| `REDIS_HOST` | No | `localhost` | Redis host |
| `REDIS_PORT` | No | `6379` | Redis port |
| `REDIS_DB` | No | `0` | Redis database number |
| `REDIS_PASSWORD` | No | None | Optional Redis password |

The checked-in `.env.example` contains placeholders only.

## Running the Chat API

```text
POST /chat
Content-Type: application/json

{
  "question": "What is MBBS abroad?"
}
```

The response includes the answer, selected route, evidence status, handoff status, cache metadata, college context and source metadata when available.

## Website integration

### Live college data

`app/college_api.py` reads the website's public API (`COLLEGE_API_URL`):

- `GET /colleges` (all pages, cached in memory for 30 minutes) to find the college a question names. It matches full names, short names, acronyms such as AIIMS or KGMU, and the city. When several colleges fit equally well, the bot asks which one is meant.
- `GET /colleges/{slug}` for fees, seats, NMC recognition, WDOMS, NMC 2021 rules, NMC alerts and the general profile.
- `GET /colleges/{slug}/closing-ranks` for cutoff and closing-rank questions (newest year).

Only colleges the staff marked ready are in the API, so the bot never sees drafts. Every answer carries the college page link and the date the data was checked. On the server next to the website, set `COLLEGE_API_URL=http://api:4000`.

### Chat window

The service serves a self-contained chat window at `/widget.js` and a test page at `/`. A page loads it with:

```html
<script src="https://api.mbbspathfinder.com/counsellor/widget.js" defer></script>
```

By default (`data-mode="test"`) the chat button shows only to people who opened the site once with `?ai=1` (remembered in the browser; `?ai=0` hides it). `data-mode="all"` shows it to every visitor. `/chat` allows browser calls only from `ALLOWED_ORIGINS` and limits each visitor to `CHAT_RATE_LIMIT` questions per 10 minutes.

### Conversations, limits and follow-ups

- The chat window sends the last few turns, and a follow-up ("and its fees?") is rewritten into a standalone question before routing.
- Every question and answer is saved in Redis for 90 days, with phone numbers and emails masked. Staff sign in at `/admin/conversations` with `COUNSELLOR_ADMIN_KEY`; chats older than 90 days are deleted.
- `CHAT_DAILY_LIMIT` caps questions per day for the whole site; `CHAT_RATE_LIMIT` caps each visitor.

### Document index

`python -m rag.build_index` builds the ChromaDB index from `data/documents/` (add `--force` to rebuild). The Docker image runs it on first start.

### Tests

```bash
pytest tests/
```

## Current Limitations

- The college data in `data/colleges.csv` is marked as research data and is not implemented as the live source.
- Redis Stack is required for startup cache initialization.
- ChromaDB vector data is local generated state and must be rebuilt or mounted for a deployment.
- Hugging Face embedding and reranker models may require downloads and system memory.
- The cross-encoder relevance threshold is provisional.
- FAQ and regulatory source records can become outdated and require periodic verification.
- The API does not currently implement an authentication or user-account system.
