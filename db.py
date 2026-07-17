# db.py
import asyncpg
from typing import Optional
from config import DATABASE_URL


async def get_db_pool() -> asyncpg.Pool:
    """Create a connection pool."""
    return await asyncpg.create_pool(DATABASE_URL, min_size=2, max_size=10)


async def save_session_message(
    pool: asyncpg.Pool,
    wallet_id: str,
    role: str,
    content: str,
    metadata: Optional[dict] = None
):
    """Save a chat message to the sessions table."""
    await pool.execute(
        """
        INSERT INTO sessions (wallet_id, role, content, metadata, created_at)
        VALUES ($1, $2, $3, $4, NOW())
        """,
        wallet_id, role, content, metadata or {}
    )


async def get_session_history(
    pool: asyncpg.Pool,
    wallet_id: str,
    limit: int = 20
) -> list[dict]:
    """Load recent chat history for a wallet."""
    rows = await pool.fetch(
        """
        SELECT role, content FROM sessions
        WHERE wallet_id = $1
        ORDER BY created_at DESC
        LIMIT $2
        """,
        wallet_id, limit
    )
    # Reverse to chronological order
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]