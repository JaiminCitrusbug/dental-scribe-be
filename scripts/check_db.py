"""Verify DB connectivity + pgvector availability. Prints status only (no secrets)."""

import asyncio
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.env_config import settings  # noqa: E402


def _asyncpg_dsn(url: str) -> str:
    # asyncpg.connect wants a plain postgresql:// DSN (strip any SQLAlchemy +driver).
    url = re.sub(r"^postgres(?:ql)?\+[a-z0-9]+://", "postgresql://", url)
    url = re.sub(r"^postgres://", "postgresql://", url)
    return url


async def main() -> None:
    if not settings.database_url:
        print("DATABASE_URL is not set in .env")
        return

    import asyncpg

    dsn = _asyncpg_dsn(settings.database_url)
    scheme = dsn.split("://", 1)[0]
    print(f"scheme            : {scheme}")

    try:
        conn = await asyncpg.connect(dsn)
    except Exception as exc:  # noqa: BLE001
        print(f"CONNECT           : FAILED -> {type(exc).__name__}: {exc}")
        return

    try:
        version = await conn.fetchval("SELECT version()")
        print(f"CONNECT           : OK")
        print(f"server            : {str(version).split(',')[0]}")

        available = await conn.fetchval(
            "SELECT count(*) FROM pg_available_extensions WHERE name = 'vector'"
        )
        installed = await conn.fetchval(
            "SELECT count(*) FROM pg_extension WHERE extname = 'vector'"
        )
        print(f"pgvector available: {'yes' if available else 'no'}")
        print(f"pgvector installed: {'yes' if installed else 'no'}")

        if not installed:
            try:
                await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
                now_installed = await conn.fetchval(
                    "SELECT count(*) FROM pg_extension WHERE extname = 'vector'"
                )
                print(
                    f"CREATE EXTENSION  : {'OK - pgvector enabled' if now_installed else 'ran but not present'}"
                )
            except Exception as exc:  # noqa: BLE001
                print(f"CREATE EXTENSION  : FAILED -> {type(exc).__name__}: {exc}")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
