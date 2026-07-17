# agent/proactive.py
import json
from openai import AsyncOpenAI
from config import QWEN_API_KEY, QWEN_BASE_URL, QWEN_MODEL
from tools.schemas import TOOL_SCHEMAS
from tools.implementations import TOOL_REGISTRY

client = AsyncOpenAI(api_key=QWEN_API_KEY, base_url=QWEN_BASE_URL)

PROACTIVE_SYSTEM_PROMPT = """You are VIGIL's proactive monitoring module.

A blockchain event just occurred on the user's wallet. Your job:
1. Investigate what happened.
2. Decide if it's worth notifying the user.
3. If yes, draft a short, plain-language notification.
4. Optionally prepare a remediation action (e.g., revoke approval).

NOTIFICATION RULES:
- Only notify if the event is genuinely security-relevant or unusual.
- Ignore routine activity (small swaps, self-transfers, known trusted protocols).
- ALWAYS notify on: new unlimited approvals, approvals to unknown contracts,
  large transfers to new addresses, interactions with risky contracts.
- Severity levels: "critical" (act now), "high" (review soon),
  "medium" (be aware), "low" (FYI).

OUTPUT FORMAT (JSON, no markdown):
{
  "should_notify": true/false,
  "severity": "critical|high|medium|low",
  "title": "Short headline (max 8 words)",
  "body": "2-3 sentences explaining what happened and why it matters. Plain language.",
  "suggested_action": {
    "kind": "revoke_approval|review|dismiss",
    "tool": "prepare_revoke_tx|none",
    "args": {...}  // only if kind != dismiss
  } | null
}

If should_notify is false, return:
{"should_notify": false}

Use tools to investigate before deciding. Check the contract, check memory,
assess risk. Don't guess."""


MAX_ITERATIONS = 6  # proactive agent should be fast


async def run_proactive_agent(
    *,
    wallet_id: str,
    wallet_address: str,
    chain_id: int,
    event_type: str,
    event_data: dict,
) -> dict:
    """
    Run the proactive agent on a blockchain event.
    Returns a structured notification object.
    """
    user_message = f"""A {event_type} event just occurred on this wallet.

Event data:
{json.dumps(event_data, indent=2)}

Investigate and decide whether to notify the user."""

    messages = [
        {"role": "system", "content": PROACTIVE_SYSTEM_PROMPT},
        {"role": "system", "content": (
            f"Context: wallet_id={wallet_id}, address={wallet_address}, "
            f"chain_id={chain_id}."
        )},
        {"role": "user", "content": user_message},
    ]
    
    for _ in range(MAX_ITERATIONS):
        response = await client.chat.completions.create(
            model=QWEN_MODEL,
            messages=messages,
            tools=TOOL_SCHEMAS,
            tool_choice="auto",
            response_format={"type": "json_object"},  # force JSON output
        )
        msg = response.choices[0].message
        messages.append(msg.model_dump())
        
        if not msg.tool_calls:
            # Final answer — parse as JSON
            try:
                return json.loads(msg.content or "{}")
            except json.JSONDecodeError:
                return {"should_notify": False, "error": "invalid_json"}
        
        # Execute tool calls
        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            
            # Inject wallet context
            args = _inject_context(args, name, wallet_id, wallet_address, chain_id)
            
            fn = TOOL_REGISTRY.get(name)
            if fn is None:
                result = {"error": f"Unknown tool: {name}"}
            else:
                try:
                    result = await fn(**args)
                except Exception as e:
                    result = {"error": f"{type(e).__name__}: {e}"}
            
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, default=str),
            })
    
    return {"should_notify": False, "error": "max_iterations"}


def _inject_context(args: dict, tool_name: str,
                    wallet_id: str, wallet_address: str, chain_id: int) -> dict:
    """Inject wallet context into tool args if missing."""
    # Find the tool's expected parameters
    for t in TOOL_SCHEMAS:
        if t["function"]["name"] == tool_name:
            props = t["function"]["parameters"].get("properties", {})
            if "wallet_id" in props and "wallet_id" not in args:
                args["wallet_id"] = wallet_id
            if "address" in props and "address" not in args:
                args["address"] = wallet_address
            if "chain_id" in props and "chain_id" not in args:
                args["chain_id"] = chain_id
            break
    return args