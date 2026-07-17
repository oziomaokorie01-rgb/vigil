# agent/stream.py
async def stream_agent(user_message: str, *, wallet_id, wallet_address,
                       chain_id=1, history=None) -> AsyncIterator[dict]:
    """
    Yields events as they happen:
      {"type": "tool_call_start", "name": "...", "args": {...}}
      {"type": "tool_call_end",   "name": "...", "result": {...}}
      {"type": "token",           "content": "..." }
      {"type": "done",            "reply": "...", "tool_calls": [...]}
    """
    messages = _build_messages(user_message, wallet_id, wallet_address,
                               chain_id, history)
    tool_calls_log = []

    for _ in range(MAX_ITERATIONS):
        stream = await client.chat.completions.create(
            model=QWEN_MODEL, messages=messages,
            tools=TOOL_SCHEMAS, tool_choice="auto", stream=True,
        )
        # Accumulate streamed chunks into a full message
        final_msg = await _accumulate_stream(stream)
        messages.append(final_msg)

        if not final_msg.get("tool_calls"):
            # Emit text tokens as they arrive (omitted here for brevity)
            yield {"type": "done", "reply": final_msg["content"],
                   "tool_calls": tool_calls_log}
            return

        for tc in final_msg["tool_calls"]:
            name = tc["function"]["name"]
            args = json.loads(tc["function"].get("arguments") or "{}")
            yield {"type": "tool_call_start", "name": name, "args": args}
            result = await TOOL_REGISTRY[name](**_inject_ctx(args, name,
                                wallet_id, wallet_address, chain_id))
            yield {"type": "tool_call_end", "name": name, "result": result}
            tool_calls_log.append({"name": name, "args": args, "result": result})
            messages.append({"role": "tool", "tool_call_id": tc["id"],
                             "content": json.dumps(result, default=str)})