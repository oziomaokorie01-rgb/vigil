# demo.py
import asyncio
from agent.loop import run_agent

async def main():
    result = await run_agent(
        user_message="Is my wallet safe? What should I fix first?",
        wallet_id="wallet_001",
        wallet_address="0xAbC123...Def456",
        chain_id=1,
    )
    print("\n=== VIGIL'S REPLY ===")
    print(result["reply"])
    print(f"\n=== TOOL CALLS ({len(result['tool_calls'])}) ===")
    for tc in result["tool_calls"]:
        print(f"  • {tc['name']}({tc['args']})")
        print(f"    → {tc['result']}")

if __name__ == "__main__":
    asyncio.run(main())