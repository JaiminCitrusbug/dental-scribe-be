# dental-scribe-be

Backend for **DentalScribe** - a dental medical-scribe platform. FastAPI (async) organized
by the domain-driven layered structure in `agents/backend.md`.

## Stack
- **FastAPI** + **Uvicorn** (async)
- **SQLAlchemy 2.0 (async)** + **asyncpg** + **Alembic** + **pgvector**
- **JWT** Bearer auth (python-jose), **passlib[bcrypt]** hashing
- Providers (ACTIVE mode): **OpenAI**, **Deepgram (SDK 7.x)**, **AWS S3 (boto3)**
- **TEST/ACTIVE dual-flow** (`ACTIVE_ENV`) - mock-first; flip to real providers with keys

## Layout
```
config/                 # env settings + async DB engine/session
src/
├─ constants/           # enums, shared constants
├─ domain/<feature>/    # ORM models + DB services (per slice)
├─ application/<feature># business orchestration (per slice)
├─ routers/             # thin FastAPI routers
├─ schemas/             # Pydantic request/response contracts
├─ infrastructure/      # response envelope, middlewares (auth/exceptions),
│  ├─ storage/          #   S3 / local (TEST) behind one interface
│  ├─ transcription/    #   Deepgram / mock (TEST)
│  └─ llm/              #   OpenAI / stub (TEST)
└─ utils/               # logging, base models, response messages
alembic/                # async migrations
main.py                 # app bootstrap + router wiring
DATABASE_SCHEMA.dbml    # canonical schema (source of truth)
```

## Run (mock-first)
```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt
copy .env.example .env            # defaults keep ACTIVE_ENV=TEST
uvicorn main:app --reload
```
- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/api/v1/health

## Database
Set `DATABASE_URL` (async form: `postgresql+asyncpg://user:pass@host:5432/db`) in `.env`.
The knowledge base needs the **pgvector** extension (`CREATE EXTENSION vector`). Run
migrations with `alembic upgrade head` (migrations are added per feature slice).

## TEST vs ACTIVE
`ACTIVE_ENV=TEST` uses local storage, a mock transcriber, and a stub LLM (no keys).
`ACTIVE_ENV=ACTIVE` uses S3 + Deepgram + OpenAI and requires the corresponding keys.
