# webhooks/alchemy.py
import hmac
import hashlib
import time
import logging
from fastapi import APIRouter, Request, HTTPException, Header
from config import ALCHEMY_WEBHOOK_SECRET

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_TIMESTAMP_DRIFT_SECONDS = 300  # 5 minutes


def verify_alchemy_signature(body: bytes, timestamp: str, signature: str) -> bool:
    """
    Verify Alchemy Notify v2 webhook signature.
    Signature = HMAC-SHA256(webhook_secret, "{timestamp}.{body}")
    """
    if not timestamp or not signature:
        return False
    
    # Reject old timestamps (replay protection)
    try:
        ts = int(timestamp)
        if abs(time.time() - ts) > MAX_TIMESTAMP_DRIFT_SECONDS:
            logger.warning(f"Stale webhook timestamp: {timestamp}")
            return False
    except ValueError:
        return False
    
    signed_payload = f"{timestamp}.".encode() + body
    expected = hmac.new(
        ALCHEMY_WEBHOOK_SECRET.encode(),
        signed_payload,
        hashlib.sha256
    ).hexdigest()
    
    return hmac.compare_digest(expected, signature)


@router.post("/webhooks/alchemy")
async def alchemy_webhook(
    request: Request,
    x_alchemy_signature: str = Header(None),
    x_alchemy_timestamp: str = Header(None),
):
    """
    Receive Alchemy Notify webhook events.
    
    Alchemy sends events like:
    - TOKEN_APPROVAL (critical for security!)
    - ERC20_TRANSFER
    - MINED_TRANSACTION
    - INTERNAL_TX
    """
    body = await request.body()
    
    # 1. Verify signature
    if not verify_alchemy_signature(body, x_alchemy_timestamp, x_alchemy_signature):
        logger.warning("Invalid webhook signature")
        raise HTTPException(status_code=401, detail="Invalid signature")
    
    # 2. Parse payload
    try:
        import json
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    
    # 3. Process asynchronously (don't block Alchemy's retry loop)
    from webhooks.processor import process_webhook_event
    import asyncio
    asyncio.create_task(process_webhook_event(payload))
    
    # 4. Respond immediately (Alchemy expects 2xx within 5s)
    return {"status": "received"}