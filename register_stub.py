"""Print the deterministic agent1q... address for AGENT_SEED (no network).

With uagents installed this derives the real address from your private seed.
Without it, it explains the step instead of inventing an address.
"""
import os
import pathlib
import sys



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

def main() -> int:
    _load_dotenv()
    seed = os.getenv("AGENT_SEED", "").strip()
    if not seed or seed.startswith("replace-with"):
        print("AGENT_SEED is not set. Copy .env.example to .env and set a "
              "private, stable seed (never commit it), then re-run.")
        return 1
    try:
        from uagents import Agent
    except ImportError:
        print("uagents not installed — cannot derive the real agent1q... "
              "address yet. Run: pip install -r requirements.txt")
        return 2
    print(Agent(name="SantaRoute Agent", seed=seed).address)
    return 0


if __name__ == "__main__":
    sys.exit(main())
