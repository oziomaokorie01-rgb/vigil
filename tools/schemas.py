# tools/schemas.py
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_wallet_summary",
            "description": "Return a high-level summary of a wallet: balance, chain, recent tx count, top protocols interacted with, and age of wallet. Use this first when asked 'is my wallet safe?' or 'what's my wallet story?'",
            "parameters": {
                "type": "object",
                "properties": {
                    "address": {"type": "string", "description": "0x wallet address"},
                    "chain_id": {"type": "integer", "description": "Chain ID, e.g. 1 for Ethereum mainnet", "default": 1}
                },
                "required": ["address"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_approvals",
            "description": "List all active token approvals (ERC-20 allowances) for a wallet. Returns spender, token, amount, whether unlimited, and when it was granted. Use to find risky or dormant approvals.",
            "parameters": {
                "type": "object",
                "properties": {
                    "address": {"type": "string"},
                    "chain_id": {"type": "integer", "default": 1},
                    "include_dormant": {"type": "boolean", "default": True,
                        "description": "Include approvals not used in >6 months"}
                },
                "required": ["address"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "check_contract",
            "description": "Run a security audit on a contract address via GoPlus. Returns risk flags: is_honeypot, is_mintable, is_proxy, can_take_back_ownership, buy/sell tax, etc. Call before recommending interaction with an unknown contract.",
            "parameters": {
                "type": "object",
                "properties": {
                    "contract_address": {"type": "string"},
                    "chain_id": {"type": "integer", "default": 1}
                },
                "required": ["contract_address"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "simulate_tx",
            "description": "Simulate an unsigned transaction and return the predicted state changes: token movements, balance deltas, approvals granted, and a human-readable summary of worst-case outcome. Use BEFORE signing anything.",
            "parameters": {
                "type": "object",
                "properties": {
                    "from_address": {"type": "string"},
                    "to_address": {"type": "string"},
                    "value_wei": {"type": "string", "default": "0"},
                    "data": {"type": "string", "description": "Hex-encoded calldata"},
                    "chain_id": {"type": "integer", "default": 1}
                },
                "required": ["from_address", "to_address", "data"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "prepare_revoke_tx",
            "description": "Build an unsigned ERC-20 revoke transaction (sets allowance to 0) for a specific spender+token. Returns the raw tx object ready for the user to sign. NEVER auto-execute — always return for human approval.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "spender": {"type": "string"},
                    "token": {"type": "string"},
                    "chain_id": {"type": "integer", "default": 1}
                },
                "required": ["owner", "spender", "token"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_memory",
            "description": "Search the user's long-term memory (trusted protocols, preferences, past decisions, wallet behavior facts) by semantic similarity. Use to personalize answers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "wallet_id": {"type": "string"},
                    "query": {"type": "string"},
                    "limit": {"type": "integer", "default": 5}
                },
                "required": ["wallet_id", "query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "save_memory",
            "description": "Persist a new fact, preference, or event to the user's long-term memory. Use when the user states a preference ('I only use Aave'), a trust decision ('I trust Uniswap'), or a notable event.",
            "parameters": {
                "type": "object",
                "properties": {
                    "wallet_id": {"type": "string"},
                    "kind": {"type": "string", "enum": ["preference", "trusted_protocol", "fact", "event"]},
                    "content": {"type": "string"}
                },
                "required": ["wallet_id", "kind", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "compute_security_score",
            "description": "Compute an overall security score (0-100) for a wallet based on approvals, contract interactions, anomalies, and phishing indicators. Returns the score plus a breakdown of deductions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "address": {"type": "string"},
                    "chain_id": {"type": "integer", "default": 1}
                },
                "required": ["address"]
            }
        }
    }
]