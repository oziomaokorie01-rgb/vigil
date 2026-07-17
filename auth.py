# auth.py
import jwt
from config import JWT_SECRET


def verify_jwt_token(token: str) -> dict:
    """
    Verify JWT and extract user + wallet context.
    
    Expected JWT payload:
    {
      "user_id": "uuid",
      "wallet_id": "uuid",
      "wallet_address": "0x...",
      "chain_id": 1,
      "exp": 1234567890
    }
    """
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        required_fields = ["user_id", "wallet_id", "wallet_address"]
        for field in required_fields:
            if field not in payload:
                raise ValueError(f"Missing field: {field}")
        return payload
    except jwt.ExpiredSignatureError:
        raise ValueError("Token expired")
    except jwt.InvalidTokenError as e:
        raise ValueError(f"Invalid token: {e}")


def create_jwt_token(user_id: str, wallet_id: str, wallet_address: str,
                     chain_id: int = 1, expires_in: int = 3600) -> str:
    """Create a JWT for WebSocket authentication."""
    import time
    payload = {
        "user_id": user_id,
        "wallet_id": wallet_id,
        "wallet_address": wallet_address,
        "chain_id": chain_id,
        "exp": int(time.time()) + expires_in
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")