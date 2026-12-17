# SantaRoute Agent 🎅

A Fetch.ai agent for **Merry Shipmas** that plans multi-stop gift-delivery
routes inside ASI:One chat: give it your stops, time windows and budget, and
it returns the optimized delivery order with arrival times, a cost estimate
against your budget, and a packing checklist.

The optimizer is **deterministic tool execution** (exact permutation search
for ≤8 stops, nearest-neighbour + 2-opt above that) — no LLM or paid API key
is needed to run or demo it, and replies land well under the 15-second SLA.

## Example prompt (1 line)

```
Plan my gift route: start at Home (0,0) at 16:30, deliver to Alice at (3,4) by 18:00, Bob at (6,0) between 17:00-19:00, Carol at (6,8) by 20:00; budget $60, 10 min per stop, speed 30 km/h
```

Coordinates are kilometres on a local grid `(x,y)`. Optional phrases:
`by HH:MM`, `between HH:MM-HH:MM`, `after HH:MM`, `budget $N`,
`N min per stop`, `speed N km/h`, `return home`. Send `help` for guidance.

## Run / test locally (no keys needed)

```bash
python3 agent.py --local-test   # runs the example prompt end-to-end
python3 test_smoke.py           # parser + optimizer + reply smoke tests
python3 register_stub.py        # prints your agent1q... address (needs seed, below)
```

## Run as an Agentverse / ASI:One agent

```bash
pip install -r requirements.txt
cp .env.example .env            # set a private, stable AGENT_SEED; never commit .env
python3 agent.py                # Agent Chat Protocol, mailbox, publish_manifest=True
```

`AGENT_SEED` determines the agent's `agent1q...` address — pick it once and
keep it stable and private. `AGENT_SLA_SECONDS=15`; the agent sends an
immediate `ChatAcknowledgement`, then a structured reply guarded by
`asyncio.wait_for`.

## Proof

- Agentverse agent address: `agent1qfll4gmrr3arjng8guq9x5p6psfxqamhl382ewt0wmwp33yvemth734k62j`
- Agentverse profile: https://agentverse.ai/agents/details/agent1qfll4gmrr3arjng8guq9x5p6psfxqamhl382ewt0wmwp33yvemth734k62j/profile
- ASI:One direct link: https://asi1.ai/ai/agent1qfll4gmrr3arjng8guq9x5p6psfxqamhl382ewt0wmwp33yvemth734k62j (@santaroute-agent)
- Example prompt: see above. Verified reply: Home → Bob → Alice → Carol,
  16.0 km, estimated $18.80 against a $60 budget.

## Files

- `santaroute.py` — parser + route optimizer (`run_specialist_task()`)
- `agent.py` — Agent Chat Protocol adapter + `--local-test`
- `register_stub.py` — derives/prints the deterministic agent address
- `test_smoke.py` — stdlib-only smoke tests
