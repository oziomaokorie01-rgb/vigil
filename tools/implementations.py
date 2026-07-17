# tools/implementations.py
import httpx
from config import ALCHEMY_API_KEY, GOPLUS_API_KEY
from typing import Any

http = httpx.AsyncClient(timeout=20)


async def get_wallet_summary(address: str, chain_id: int = 1) -> dict:
    # Alchemy: alchemy_getTokenBalances + getAssetTransfers
    bal_resp = await http.post(
        f"https://eth-mainnet.g.alchemy.com/v2/{ALCHEMY_API_KEY}",
        json={"jsonrpc":"2.0","id":1,"method":"alchemy_getTokenBalances",
              "params":[address, "erc20"]}
    )
    # ... aggregate top tokens, tx count, first tx date, top protocols
    return {
        "address": address,
        "chain_id": chain_id,
        "eth_balance": "1.234",
        "top_tokens": [{"symbol": "USDC", "balance": "5000"}],
        "total_tx_count": 412,
        "wallet_age_days": 890,
        "top_protocols": ["uniswap", "aave", "lido"]
    }


async def get_approvals(address: str, chain_id: int = 1,
                        include_dormant: bool = True) -> list[dict]:
    # Revoke.cash API or Alchemy
    return [
        {"spender": "0xdead...beef", "token": "USDC", "symbol": "USDC",
         "amount": "unlimited", "unlimited": True,
         "granted_at": "2024-01-15", "last_used": "2024-02-01",
         "dormant_days": 500},
    ]


async def check_contract(contract_address: str, chain_id: int = 1) -> dict:
    # GoPlus: https://api.gopluslabs.io/api/v1/contract_security/{chain_id}
    resp = await http.get(
        f"https://api.gopluslabs.io/api/v1/contract_security/{chain_id}",
        params={"contract_addresses": contract_address}
    )
    data = resp.json().get("result", {}).get(contract_address.lower(), {})
    return {
        "contract": contract_address,
        "is_honeypot": data.get("is_honeypot") == "1",
        "is_mintable": data.get("is_mintable") == "1",
        "is_proxy": data.get("is_proxy") == "1",
        "can_take_back_ownership": data.get("can_take_back_ownership") == "1",
        "is_open_source": data.get("is_open_source") == "1",
        "slippage_modifiable": data.get("slippage_modifiable") == "1",
    }


async def simulate_tx(from_address: str, to_address: str, data: str,
                      value_wei: str = "0", chain_id: int = 1) -> dict:
    # Tenderly or Alchemy simulateExecution
    return {
        "success": True,
        "balance_changes": [
            {"token": "USDC", "delta": "-1000", "direction": "out"}
        ],
        "approvals_granted": [],
        "risk_flags": [],
        "summary": "You will send 1000 USDC. No new permissions granted."
    }


async def prepare_revoke_tx(owner: str, spender: str, token: str,
                            chain_id: int = 1) -> dict:
    # ERC-20 approve(spender, 0) calldata
    ERC20_APPROVE_SIG = "0x095ea7b3"
    padded_spender = spender.lower().replace("0x", "").zfill(64)
    zero = "0".zfill(64)
    calldata = ERC20_APPROVE_SIG + padded_spender + zero
    return {
        "to": token,
        "from": owner,
        "value": "0",
        "data": calldata,
        "chain_id": chain_id,
        "explanation": f"This revokes {spender}'s permission to spend {token}."
    }


async def search_memory(wallet_id: str, query: str, limit: int = 5) -> list[dict]:
    # pgvector similarity search on memory_entries
    return [
        {"kind": "trusted_protocol", "content": "User trusts Uniswap and Aave",
         "created_at": "2026-05-01"}
    ]


async def save_memory(wallet_id: str, kind: str, content: str) -> dict:
    # Embed with Qwen text-embedding-v3, insert into pgvector
    return {"saved": True, "id": "mem_abc123"}


async def compute_security_score(address: str, chain_id: int = 1) -> dict:
    # Combine rule-based signals
    return {
        "score": 84,
        "breakdown": [
            {"factor": "unlimited_approvals", "deduction": -10, "count": 2},
            {"factor": "dormant_approvals", "deduction": -4, "count": 3},
            {"factor": "unverified_contracts", "deduction": -2, "count": 1},
        ]
    }


# Registry: name -> callable
TOOL_REGISTRY = {
    "get_wallet_summary": get_wallet_summary,
    "get_approvals": get_approvals,
    "check_contract": check_contract,
    "simulate_tx": simulate_tx,
    "prepare_revoke_tx": prepare_revoke_tx,
    "search_memory": search_memory,
    "save_memory": save_memory,
    "compute_security_score": compute_security_score,
}