# agent/loop.py
import json
from typing import AsyncIterator
from openai import AsyncOpenAI
from config import QWEN_API_KEY, QWEN_BASE_URL, QWEN_MODEL
from tools.schemas import TOOL_SCHEMAS
from tools.implementations import TOOL_REGISTRY

client = AsyncOpenAI(api_key=QWEN_API_KEY, base_url=QWEN_BASE_URL)

SYSTEM_PROMPT = """You are VIGIL, a personal wallet security analyst.

Your mission: keep the user's crypto safe by watching their on-chain
behavior, reasoning about risks, and preparing remediation actions.

Rules:
1. Explain everything in plain language. Translate jargon
   ("Explain Like I'm New").
2. Prioritize findings by potential financial impact.
3. NEVER execute a transaction. Always prepare unsigned tx data
   and present it for human approval.
4. Use memory to personalize answers. Recall trusted protocols,
   preferences, and past decisions.
5. Be proactive: if you spot a new risk, surface it without waiting.
6. When uncertain, say so and propose a next investigation step.
7. When asked about safety, call compute_security_score first,
   then get_approvals, then investigate the top findings.

Always think step-by-step. Call the tools you need. Synthesize
a clear, human answer at the end."""


MAX_ITERATIONS = 10  # hard cap to prevent runaway loops


async def run_agent(
    user_message: str,
    *,
    wallet_id: str,
    wallet_address: str,
    chain_id: int = 1,
    history: list[dict] | None = None,
) -> dict:
    """
    Run one full agent turn. Returns:
      {
        "reply": str,                  # final assistant message
        "tool_calls": [...],           # every tool the agent called
        "messages": [...],             # full message log for persistence
        "iterations": int
      }
    """
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": (
            f"Current context: wallet_id={wallet_id}, "
            f"address={wallet_address}, chain_id={chain_id}."
        )},
    ]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    tool_calls_log: list[dict] = []
    iterations = 0

    while iterations < MAX_ITERATIONS:
        iterations += 1

        response = await client.chat.completions.create(
            model=QWEN_MODEL,
            messages=messages,
            tools=TOOL_SCHEMAS,
            tool_choice="auto",
        )
        msg = response.choices[0].message
        messages.append(msg.model_dump())

        # TERMINATION: no tool calls → final answer
        if not msg.tool_calls:
            return {
                "reply": msg.content or "",
                "tool_calls": tool_calls_log,
                "messages": messages,
                "iterations": iterations,
            }

        # EXECUTE each tool call and append results
        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}

            # Inject wallet context if the tool expects it but LLM omitted it
            if "wallet_id" in _expected_args(name) and "wallet_id" not in args:
                args["wallet_id"] = wallet_id
            if "address" in _expected_args(name) and "address" not in args:
                args["address"] = wallet_address
            if "chain_id" in _expected_args(name) and "chain_id" not in args:
                args["chain_id"] = chain_id

            fn = TOOL_REGISTRY.get(name)
            if fn is None:
                result = {"error": f"Unknown tool: {name}"}
            else:
                try:
                    result = await fn(**args)
                except Exception as e:
                    result = {"error": f"{type(e).__name__}: {e}"}

            tool_calls_log.append({
                "name": name, "args": args, "result": result
            })

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, default=str),
            })

    return {
        "reply": "[VIGIL] Reached max iterations. Please rephrase.",
        "tool_calls": tool_calls_log,
        "messages": messages,
        "iterations": iterations,
    }


def _expected_args(tool_name: str) -> list[str]:
    """Look up a tool's parameter names from its schema."""
    for t in TOOL_SCHEMAS:
        if t["function"]["name"] == tool_name:
            return list(t["function"]["parameters"].get("properties", {}).keys())
    return []