# notifications/push.py
import logging
from server import manager  # reuse the existing connection manager

logger = logging.getLogger(__name__)


async def push_to_connected_clients(wallet_id: str, notification: dict):
    """
    Push a notification to all WebSocket clients currently watching this wallet.
    """
    # Look up which user_ids have this wallet active
    user_ids = await _get_users_watching_wallet(wallet_id)
    
    for user_id in user_ids:
        try:
            await manager.send_json(user_id, {
                "type": "proactive_notification",
                "payload": notification,
            })
            logger.info(f"Pushed notification to user {user_id}")
        except Exception as e:
            logger.error(f"Failed to push to {user_id}: {e}")


async def _get_users_watching_wallet(wallet_id: str) -> list[str]:
    """
    Look up active connections watching this wallet.
    In production, this would be a Redis set: `wallet_watchers:{wallet_id}`.
    For the hackathon, we extend ConnectionManager to track wallet_id per connection.
    """
    # Simple implementation: iterate active connections
    # (In production, maintain a wallet_id -> [user_ids] index)
    user_ids = []
    for user_id, ws in manager.active_connections.items():
        # Each connection stores its current wallet_id
        if getattr(ws, "current_wallet_id", None) == wallet_id:
            user_ids.append(user_id)
    return user_ids