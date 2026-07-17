import json
import asyncio
import logging
from datetime import datetime
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import asyncpg

from agent.stream import stream_agent
from db import get_db_pool, save_session_message, get_session_history
from auth import (
    verify_jwt_token,
    get_user_from_token,
    create_jwt_token,
)

from webhooks.alchemy import router as webhook_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Connection Manager
# ─────────────────────────────────────────────────────────────────────────────

class ConnectionManager:
    """Manages active WebSocket connections per user."""

    def __init__(self):
        # user_id -> WebSocket
        self.active_connections: dict[str, WebSocket] = {}

    async def connect(self, websocket: WebSocket, user_id: str):
        await websocket.accept()
        self.active_connections[user_id] = websocket
        logger.info(f"User {user_id} connected")

    def disconnect(self, user_id: str):
        if user_id in self.active_connections:
            del self.active_connections[user_id]
            logger.info(f"User {user_id} disconnected")

    async def send_json(self, user_id: str, data: dict):
        if user_id in self.active_connections:
            await self.active_connections[user_id].send_json(data)


manager = ConnectionManager()


# ─────────────────────────────────────────────────────────────────────────────
# Message Protocol
# ─────────────────────────────────────────────────────────────────────────────

class ClientMessage(BaseModel):
    """Incoming message from client."""
    type: str  # "chat", "ping", "set_wallet"
    payload: dict


class ServerMessage(BaseModel):
    """Outgoing message to client."""
    type: str  # "token", "tool_call_start", "tool_call_end",
               # "done", "error", "pong"
    payload: dict


# ─────────────────────────────────────────────────────────────────────────────
# FastAPI App
# ─────────────────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: init DB pool
    app.state.db_pool = await get_db_pool()
    logger.info("Database pool initialized")

    yield

    # Shutdown: close DB pool
    await app.state.db_pool.close()
    logger.info("Database pool closed")


app = FastAPI(
    title="VIGIL API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # Next.js dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(webhook_router)
# ─────────────────────────────────────────────────────────────────────────────
# WebSocket Endpoint
# ─────────────────────────────────────────────────────────────────────────────

@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket, token: str):
    """
    WebSocket chat endpoint.

    Protocol:
    - Client sends:
      {"type":"chat","payload":{"message":"Is my wallet safe?"}}

    - Server streams:
      {"type":"tool_call_start","payload":{...}}
      {"type":"tool_call_end","payload":{...}}
      {"type":"token","payload":{"content":"..."}}
      {"type":"done","payload":{"reply":"...","tool_calls":[]}}

    Authentication:
    - Token passed as:
      /ws/chat?token=eyJhbGc...

    - Token must contain:
      user_id
      wallet_id
      wallet_address
      chain_id
    """

    # 1. Authenticate
    try:
        user_data = verify_jwt_token(token)

        user_id = user_data["user_id"]
        wallet_id = user_data["wallet_id"]
        wallet_address = user_data["wallet_address"]
        chain_id = user_data.get("chain_id", 1)

    except Exception as e:
        await websocket.close(
            code=4001,
            reason=f"Authentication failed: {e}"
        )
        return
        websocket.current_wallet_id = wallet_id

    # 2. Connect
    await manager.connect(websocket, user_id)

    # 3. Load session history
    try:
        history = await get_session_history(
            app.state.db_pool,
            wallet_id,
            limit=20,
        )

    except Exception as e:
        logger.error(f"Failed to load history: {e}")
        history = []

    # 4. Handle messages
    try:
        while True:

            raw = await websocket.receive_text()

            try:
                msg = ClientMessage(**json.loads(raw))

            except json.JSONDecodeError:
                await manager.send_json(
                    user_id,
                    {
                        "type": "error",
                        "payload": {
                            "message": "Invalid JSON"
                        },
                    },
                )
                continue
                        # Handle different message types
            if msg.type == "ping":
                await manager.send_json(
                    user_id,
                    {
                        "type": "pong",
                        "payload": {},
                    },
                )

            elif msg.type == "set_wallet":
                # Allow client to switch wallet context
                new_wallet_id = msg.payload.get("wallet_id")
                new_address = msg.payload.get("address")
                new_chain_id = msg.payload.get("chain_id", 1)

                if new_wallet_id and new_address:
                    wallet_id = new_wallet_id
                    wallet_address = new_address
                    chain_id = new_chain_id
                if new_wallet_id:
                 websocket.current_wallet_id = new_wallet_id

                 history = await get_session_history(
                        app.state.db_pool,
                        wallet_id,
                        limit=20,
                    )

                  await manager.send_json(
                        user_id,
                        {
                            "type": "wallet_switched",
                            "payload": {
                                "wallet_id": wallet_id,
                            },
                        },
                    )

            elif msg.type == "chat":
                user_message = msg.payload.get("message", "").strip()

                if not user_message:
                    continue

                # Save user message to DB
                await save_session_message(
                    app.state.db_pool,
                    wallet_id,
                    role="user",
                    content=user_message,
                )

                # Stream agent response
                try:
                    full_reply = ""
                    tool_calls = []

                    async for event in stream_agent(
                        user_message=user_message,
                        wallet_id=wallet_id,
                        wallet_address=wallet_address,
                        chain_id=chain_id,
                        history=history,
                    ):

                        # Forward event to client
                        await manager.send_json(
                            user_id,
                            {
                                "type": event["type"],
                                "payload": {
                                    k: v
                                    for k, v in event.items()
                                    if k != "type"
                                },
                            },
                        )

                        # Accumulate response
                        if event["type"] == "token":
                            full_reply += event.get("content", "")

                        elif event["type"] == "done":
                            full_reply = event.get(
                                "reply",
                                full_reply,
                            )
                            tool_calls = event.get(
                                "tool_calls",
                                [],
                            )

                    # Save assistant response
                    await save_session_message(
                        app.state.db_pool,
                        wallet_id,
                        role="assistant",
                        content=full_reply,
                        metadata={
                            "tool_calls": tool_calls,
                        },
                    )

                    # Refresh history
                    history = await get_session_history(
                        app.state.db_pool,
                        wallet_id,
                        limit=20,
                    )

                except Exception as e:
                    logger.error(
                        f"Agent error: {e}",
                        exc_info=True,
                    )

                    await manager.send_json(
                        user_id,
                        {
                            "type": "error",
                            "payload": {
                                "message": f"Agent error: {str(e)}"
                            },
                        },
                    )

            else:
                await manager.send_json(
                    user_id,
                    {
                        "type": "error",
                        "payload": {
                            "message": f"Unknown message type: {msg.type}"
                        },
                    },
                )

    except WebSocketDisconnect:
        manager.disconnect(user_id)

    except Exception as e:
        logger.error(
            f"WebSocket error: {e}",
            exc_info=True,
        )
        manager.disconnect(user_id)
        # ─────────────────────────────────────────────────────────────────────────────
# Health Check
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat(),
    }


# ─────────────────────────────────────────────────────────────────────────────
# WebSocket Token Endpoint
# ─────────────────────────────────────────────────────────────────────────────

@app.post("/auth/ws-token")
async def get_ws_token(
    user_id: str,
    wallet_id: str,
    wallet_address: str,
    chain_id: int = 1,
):
    """
    Generate a short-lived JWT for WebSocket authentication.

    In production, this should only be callable after the
    user has authenticated (for example, after wallet
    signature verification).
    """

    token = create_jwt_token(
        user_id=user_id,
        wallet_id=wallet_id,
        wallet_address=wallet_address,
        chain_id=chain_id,
        expires_in=3600,  # 1 hour
    )

    return {
        "token": token,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Run
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
    )