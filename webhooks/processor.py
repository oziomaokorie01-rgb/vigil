# webhooks/processor.py
import json
import logging
import redis.asyncio as redis
from typing import Optional
from config import REDIS_URL
from db import get_db_pool

logger = logging.getLogger(__name__)

redis_client = redis.from_url(REDIS_URL, decode_responses=True)

# How long to remember a webhook ID for dedup (24h)
DEDUP_TTL_SECONDS = 86400


# Events we care about for proactive security monitoring
INTERESTING_EVENT_TYPES = {
    "TOKEN_APPROVAL",      # Highest priority — approvals are the #1 attack vector
    "ERC20_TRANSFER",      # Large or unusual transfers
    "MINED_TRANSACTION",   # Contract interactions
}


async def process_webhook_event(payload: dict):
    """
    Main entry point for processing an Alchemy webhook event.
    """
    try:
        event_id = payload.get("id")
        event_type = payload.get("event", {}).get("type")
        
        # 1. Dedup
        if not event_id:
            logger.warning("Webhook missing event ID")
            return
        
        dedup_key = f"webhook:seen:{event_id}"
        if await redis_client.exists(dedup_key):
            logger.info(f"Duplicate webhook {event_id}, skipping")
            return
        await redis_client.set(dedup_key, "1", ex=DEDUP_TTL_SECONDS)
        
        # 2. Filter to interesting events
        if event_type not in INTERESTING_EVENT_TYPES:
            logger.debug(f"Ignoring uninteresting event type: {event_type}")
            return
        
        # 3. Extract wallet + chain
        network = payload.get("event", {}).get("network", "ETH_MAINNET")
        chain_id = _network_to_chain_id(network)
        event_data = payload.get("event", {}).get("data", {})
        
        # Alchemy sends block-level events with multiple transactions
        # We need to fan out per-wallet
        wallets_to_notify = await _find_wallets_for_event(event_data, chain_id)
        
        if not wallets_to_notify:
            return
        
        # 4. For each affected wallet, wake the proactive agent
        for wallet in wallets_to_notify:
            await _wake_agent_for_wallet(
                wallet_id=wallet["id"],
                wallet_address=wallet["address"],
                chain_id=chain_id,
                event_type=event_type,
                event_data=event_data,
            )
    
    except Exception as e:
        logger.error(f"Webhook processing failed: {e}", exc_info=True)


def _network_to_chain_id(network: str) -> int:
    mapping = {
        "ETH_MAINNET": 1,
        "ETH_SEPOLIA": 11155111,
        "MATIC_MAINNET": 137,
        "ARB_MAINNET": 42161,
        "OPT_MAINNET": 10,
    }
    return mapping.get(network, 1)


async def _find_wallets_for_event(event_data: dict, chain_id: int) -> list[dict]:
    """
    Find all monitored wallets involved in this event.
    We look at from_address, to_address, and any addresses mentioned in logs.
    """
    pool = await get_db_pool()
    
    # Collect all addresses mentioned in the event
    candidate_addresses = set()
    if "from_address" in event_data:
        candidate_addresses.add(event_data["from_address"].lower())
    if "to_address" in event_data:
        candidate_addresses.add(event_data["to_address"].lower())
    
    if not candidate_addresses:
        return []
    
    # Query which of these are monitored wallets
    rows = await pool.fetch(
        """
        SELECT id, address FROM wallets
        WHERE chain_id = $1 AND LOWER(address) = ANY($2)
          AND monitoring_enabled = true
        """,
        chain_id,
        list(candidate_addresses),
    )
    
    return [{"id": str(r["id"]), "address": r["address"]} for r in rows]


async def _wake_agent_for_wallet(
    wallet_id: str,
    wallet_address: str,
    chain_id: int,
    event_type: str,
    event_data: dict,
):
    """
    Wake the proactive agent to analyze the event and generate a notification.
    """
    from agent.proactive import run_proactive_agent
    from notifications.service import create_notification
    
    logger.info(f"Waking proactive agent for wallet {wallet_id}, event {event_type}")
    
    result = await run_proactive_agent(
        wallet_id=wallet_id,
        wallet_address=wallet_address,
        chain_id=chain_id,
        event_type=event_type,
        event_data=event_data,
    )
    
    if result.get("should_notify"):
        await create_notification(
            wallet_id=wallet_id,
            severity=result["severity"],
            title=result["title"],
            body=result["body"],
            suggested_action=result.get("suggested_action"),
            raw_event=event_data,
        )