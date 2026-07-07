"""CLI: ingest the kb_content/ markdown docs into the knowledge base (chunk -> embed -> store).

Run once per environment, and again whenever kb_content/ changes:

    python scripts/kb_ingest.py                 # production (requires ACTIVE llm flow)
    python scripts/kb_ingest.py --allow-stub    # local dev with offline stub embeddings
    python scripts/kb_ingest.py --dir path/to/kb_content

Embeddings use the configured LLM flow:
  - ACTIVE (LLM_ENV=ACTIVE or ACTIVE_ENV=ACTIVE) -> real OpenAI embeddings (billable).
    THIS is what production needs so KB retrieval is semantic.
  - TEST -> deterministic stub embeddings (offline, NOT semantic). Refused unless
    --allow-stub is passed, so a stub KB never lands in production by accident.

Re-ingest is idempotent per document (a document's chunks are replaced).
"""

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import src.domain.registry  # noqa: F401,E402  (register ORM models)
from config.db_connection import get_sessionmaker  # noqa: E402
from config.env_config import settings  # noqa: E402
from src.application.knowledge_base.ingest import ingest_directory  # noqa: E402

BE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


async def _run(directory: str) -> dict:
    session_factory = get_sessionmaker()
    async with session_factory() as session:
        return await ingest_directory(session, directory)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest the dental knowledge base markdown into the database."
    )
    parser.add_argument(
        "--dir",
        default=os.path.join(BE_ROOT, "kb_content"),
        help="Directory of knowledge-base markdown files (default: kb_content/).",
    )
    parser.add_argument(
        "--allow-stub",
        action="store_true",
        help="Allow ingesting with TEST stub embeddings (local dev only; never in production).",
    )
    args = parser.parse_args()

    if not settings.database_url:
        sys.exit("ERROR: DATABASE_URL is not set. Configure it in .env before ingesting.")

    if not os.path.isdir(args.dir):
        sys.exit(f"ERROR: knowledge-base directory not found: {args.dir}")

    files = [f for f in os.listdir(args.dir) if f.endswith(".md")]
    if not files:
        sys.exit(f"ERROR: no .md files found in {args.dir}")

    llm_flow = settings.flow_for("llm")
    if llm_flow != "ACTIVE" and not args.allow_stub:
        sys.exit(
            "Refusing to ingest with stub embeddings (LLM flow is TEST).\n"
            "  For production: set LLM_ENV=ACTIVE (or ACTIVE_ENV=ACTIVE) with a valid "
            "OPENAI_API_KEY, then re-run.\n"
            "  For local dev with offline stub embeddings: re-run with --allow-stub."
        )

    embed_kind = "OpenAI (semantic, billable)" if llm_flow == "ACTIVE" else "stub (NOT semantic)"
    print(f"Ingesting {len(files)} docs from {args.dir}  (llm flow: {llm_flow} -> {embed_kind})")

    result = asyncio.run(_run(args.dir))
    print(f"Done: ingested {result['documents']} documents, {result['chunks']} chunks.")


if __name__ == "__main__":
    main()
