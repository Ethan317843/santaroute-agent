"""Smoke tests: python3 test_smoke.py  (stdlib only, no keys, <15s)."""
import asyncio
import time

from agent import handle_text
from santaroute import EXAMPLE_PROMPT, optimize, parse_request, run_specialist_task


def check(name, cond):
    print(f"{'PASS' if cond else 'FAIL'}  {name}")
    assert cond, name


def main():
    req = parse_request(EXAMPLE_PROMPT)
    check("parses 3 stops", [s.name for s in req.stops] == ["Alice", "Bob", "Carol"])
    check("parses budget/service/speed",
          req.budget == 60 and req.service_min == 10 and req.speed_kmh == 30)
    check("parses windows", req.stops[0].latest == 18 * 60
          and req.stops[1].earliest == 17 * 60 and req.stops[1].latest == 19 * 60)
    order = [s.name for s in optimize(req)]
    check("optimizer returns all stops", sorted(order) == ["Alice", "Bob", "Carol"])

    t0 = time.perf_counter()
    reply = run_specialist_task(EXAMPLE_PROMPT)
    elapsed = time.perf_counter() - t0
    for needle in ["SantaRoute plan", "Alice", "Bob", "Carol", "Budget",
                   "Checklist", "Est. cost"]:
        check(f"reply contains {needle!r}", needle in reply)
    check(f"reply fast ({elapsed:.3f}s < 15s)", elapsed < 15)

    check("help prompt", "Try:" in run_specialist_task("help"))
    check("no-stops prompt guides user",
          "couldn't find" in run_specialist_task("plan something nice"))
    check("over-budget flagged",
          "over" in run_specialist_task(EXAMPLE_PROMPT.replace("$60", "$1")))
    check("async SLA wrapper", "SantaRoute plan" in asyncio.run(handle_text(EXAMPLE_PROMPT)))
    many = "start at Depot (0,0) at 09:00, " + ", ".join(
        f"P{i} at ({i},{(i * 7) % 13}) by 20:00" for i in range(1, 13))
    check("12 stops (2-opt path) completes", "12 stops" in run_specialist_task(many))
    print("\nAll smoke tests passed.")


if __name__ == "__main__":
    main()
