# notifications/service.py
import logging
import uuid
from datetime import datetime
from db import get_db_pool
from notifications.push import push_to_connected_clients

logger = logging.getLogger(__name__)


async def create_notification(
    *,
    wallet_id: str,
    severity: str,
    title: str,
    body: str,
    suggested_action: dict | None = None,
    raw_event: dict | None = None,
) -> dict:
    """
    Persist a notification and push it to connected clients.
    """
    pool = await get_db_pool()
    notification_id = str(uuid.uuid4())
    now = datetime.utcnow()
    
    # 1. Persist to DB (so offline users see it when they reconnect)
    await pool.execute(
        """
        INSERT INTO notifications
          (id, wallet_id, severity, title, body, suggested_action, raw_event,
           read, created_at)
        VALUES ($1, $2, $3, $4, $5, $6, $7, false, $8)
        """,
        notification_id,
        wallet_id,
        severity,
        title,
        body,
        suggested_action,
        raw_event,
        now,
    )
    
    notification = {
        "id": notification_id,
        "wallet_id": wallet_id,
        "severity": severity,
        "title": title,
        "body": body,
        "suggested_action": suggested_action,
        "read": False,
        "created_at": now.isoformat(),
    }
    
    # 2. Push to any connected clients for this wallet
    await push_to_connected_clients(wallet_id, notification)
    
    logger.info(f"Created notification {notification_id} for wallet {wallet_id}")
    return notification


async def get_unread_notifications(wallet_id: str, limit: int = 50) -> list[dict]:
    """Fetch unread notifications for a wallet (shown on reconnect)."""
    pool = await get_db_pool()
    rows = await pool.fetch(
        """
        SELECT id, severity, title, body, suggested_action, created_at
        FROM notifications
        WHERE wallet_id = $1 AND read = false
        ORDER BY created_at DESC
        LIMIT $2
        """,
        wallet_id,
        limit,
    )
    return [dict(r) for r in rows]


async def mark_read(notification_id: str):
    pool = await get_db_pool()
    await pool.execute(
        "UPDATE notifications SET read = true WHERE id = $1",
        notification_id,
    )