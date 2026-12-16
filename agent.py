"""SantaRoute Agent — Fetch.ai Agent Chat Protocol adapter.

Local test (no dependencies, no keys):  python3 agent.py --local-test
Run for Agentverse/ASI:One:             pip install -r requirements.txt
                                        cp .env.example .env  # set AGENT_SEED
                                        python3 agent.py
AGENT_SEED must be private + stable (it determines the agent1q... address).
Never commit a real seed. AGENT_SLA_SECONDS=15 per Merry Shipmas starter.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import pathlib
import sys
import time

from santaroute import EXAMPLE_PROMPT, run_specialist_task

def _load_dotenv(path=".env"):
    """Minimal .env loader (stdlib only); existing env vars win."""
    try:
        for line in pathlib.Path(path).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    except FileNotFoundError:
        pass

_load_dotenv()


SLA_SECONDS = float(os.getenv("AGENT_SLA_SECONDS", "15"))


async def handle_text(text: str) -> str:
    """Run the specialist under the SLA guard; never raise to the caller."""
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(run_specialist_task, text), timeout=SLA_SECONDS)
    except asyncio.TimeoutError:
        return "⏱️ That route took too long to optimize — try fewer stops."
    except Exception as exc:  # keep ASI:One chat alive on any parse surprise
        return f"⚠️ SantaRoute hit a snag ({type(exc).__name__}). Try: {EXAMPLE_PROMPT}"


def build_agent():
    """Construct the uAgents agent with Agent Chat Protocol (ACP)."""
    from datetime import datetime, timezone
    from uuid import uuid4

    from uagents import Agent, Context, Protocol
    from uagents_core.contrib.protocols.chat import (
        ChatAcknowledgement, ChatMessage, EndSessionContent, TextContent,
        chat_protocol_spec,
    )

    seed = os.getenv("AGENT_SEED", "").strip()
    if not seed or seed.startswith("replace-with"):
        raise SystemExit("Set a private, stable AGENT_SEED in .env first "
                         "(see .env.example). It fixes your agent1q... address.")
    agent = Agent(
        name="SantaRoute Agent",
        seed=seed,
        mailbox=os.getenv("AGENT_MAILBOX", "true").lower() == "true",
    )
    protocol = Protocol(spec=chat_protocol_spec)

    @protocol.on_message(ChatMessage)
    async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
        # Immediate acknowledgement, then the structured reply (<15s SLA).
        await ctx.send(sender, ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
        text = "".join(c.text for c in msg.content if isinstance(c, TextContent))
        reply = await handle_text(text)
        await ctx.send(sender, ChatMessage(
            timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
            content=[TextContent(type="text", text=reply),
                     EndSessionContent(type="end-session")]))

    @protocol.on_message(ChatAcknowledgement)
    async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        ctx.logger.info(f"ack from {sender} for {msg.acknowledged_msg_id}")

    agent.include(protocol, publish_manifest=True)
    return agent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--local-test", action="store_true",
                    help="run the example prompt locally and print the reply")
    ap.add_argument("--prompt", default=EXAMPLE_PROMPT)
    args = ap.parse_args()
    if args.local_test:
        t0 = time.perf_counter()
        print(asyncio.run(handle_text(args.prompt)))
        print(f"\n[local-test ok in {time.perf_counter() - t0:.3f}s, "
              f"SLA {SLA_SECONDS:.0f}s]")
        return 0
    try:
        agent = build_agent()
    except ImportError:
        print("uagents not installed. Run: pip install -r requirements.txt\n"
              "Local check without it:  python3 agent.py --local-test",
              file=sys.stderr)
        return 2
    print(f"SantaRoute Agent address: {agent.address}")
    agent.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
