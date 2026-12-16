"""SantaRoute Agent — Agentverse hosted single-file version.
Paste this whole file into an Agentverse hosted agent (blank agent),
name it "SantaRoute Agent", then Start it. It implements the Agent Chat
Protocol so ASI:One can discover and chat with it.
"""
from __future__ import annotations

import itertools
import math
import re
from dataclasses import dataclass, field

EXAMPLE_PROMPT = (
    "Plan my gift route: start at Home (0,0) at 16:30, deliver to "
    "Alice at (3,4) by 18:00, Bob at (6,0) between 17:00-19:00, "
    "Carol at (6,8) by 20:00; budget $60, 10 min per stop, speed 30 km/h"
)


@dataclass
class Stop:
    name: str
    x: float
    y: float
    earliest: int | None = None  # minutes since midnight
    latest: int | None = None
    note: str = ""


@dataclass
class Request:
    start_name: str = "Start"
    start: tuple[float, float] = (0.0, 0.0)
    start_min: int = 16 * 60
    stops: list[Stop] = field(default_factory=list)
    budget: float | None = None
    service_min: int = 10
    speed_kmh: float = 30.0
    return_home: bool = False
    coords_assumed: bool = False


def _time(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def _fmt(minutes: float) -> str:
    minutes = int(round(minutes)) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_request(text: str) -> Request:
    req = Request()
    t = " " + text.strip() + " "

    m = re.search(r"budget\s*\$?\s*(\d+(?:\.\d+)?)", t, re.I)
    if m:
        req.budget = float(m.group(1))
    m = re.search(r"(\d+)\s*min(?:utes)?\s*(?:per|each|at each)\s*stop", t, re.I)
    if m:
        req.service_min = int(m.group(1))
    m = re.search(r"speed\s*(\d+(?:\.\d+)?)\s*km/h", t, re.I)
    if m:
        req.speed_kmh = float(m.group(1))
    if re.search(r"return\s+(?:home|to start|back)", t, re.I):
        req.return_home = True

    # Start point: "start at Home (0,0) at 16:30" / "starting from Depot (1,2)"
    m = re.search(
        r"start(?:ing)?\s+(?:at|from)\s+"
        r"([A-Za-z]+(?:\s(?!at\b|by\b)[A-Za-z]+)?)"
        r"\s*(?:\(\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\))?"
        r"(?:\s+at\s+(\d{1,2}:\d{2}))?",
        t, re.I,
    )
    if m:
        req.start_name = m.group(1).strip()
        if m.group(2):
            req.start = (float(m.group(2)), float(m.group(3)))
        if m.group(4):
            req.start_min = _time(m.group(4))
    else:
        m = re.search(r"(?:leave|depart|begin)\s+at\s+(\d{1,2}:\d{2})", t, re.I)
        if m:
            req.start_min = _time(m.group(1))

    # Stops, one comma/semicolon segment each:
    # "deliver to Alice at (3,4) by 18:00" / "Bob at (6,0) between 17:00-19:00"
    # "Carol - 12 Oak St (6,8)" / "Dan by 19:30"
    skip_words = ("budget", "min per stop", "speed", "return home")
    seen: set[str] = set()
    for seg in re.split(r"[,;](?![^()]*\))", text):  # not commas in (x,y)
        low = seg.lower()
        if any(w in low for w in skip_words):
            continue
        if re.search(r"\bstart(?:ing)?\s+(?:at|from)\b", low):
            continue
        name_m = (re.search(r"(?:deliver\s+to|drop\s+off\s+(?:at\s+)?|visit)\s+"
                            r"([A-Z][A-Za-z0-9]+(?:\s[A-Z][A-Za-z0-9]+)?)", seg)
                  or re.match(r"\s*(?:and\s+)?([A-Z][A-Za-z0-9]+(?:\s[A-Z][A-Za-z0-9]+)?)\b", seg))
        if not name_m:
            continue
        name = name_m.group(1).strip()
        coord = re.search(r"\(\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)", seg)
        between = re.search(r"between\s+(\d{1,2}:\d{2})\s*[-\u2013]\s*(\d{1,2}:\d{2})", seg, re.I)
        by = re.search(r"\bby\s+(\d{1,2}:\d{2})", seg, re.I)
        after = re.search(r"\bafter\s+(\d{1,2}:\d{2})", seg, re.I)
        if name in seen or name.split()[0] in {"Plan", "SantaRoute"}:
            continue
        if not (coord or between or by or after or "deliver" in low):
            continue
        seen.add(name)
        if coord:
            x, y = float(coord.group(1)), float(coord.group(2))
        else:  # no coords: deterministic ring position, flagged as estimate
            req.coords_assumed = True
            ang = len(req.stops) * 2.39996  # golden angle
            r = 3.0 + len(req.stops)
            x, y = round(r * math.cos(ang), 2), round(r * math.sin(ang), 2)
        earliest = between.group(1) if between else (after.group(1) if after else None)
        latest = between.group(2) if between else (by.group(1) if by else None)
        req.stops.append(Stop(
            name=name, x=x, y=y,
            earliest=_time(earliest) if earliest else None,
            latest=_time(latest) if latest else None,
        ))
    return req


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _evaluate(req: Request, order: list[Stop]):
    """Return (score, legs) where legs = [(stop, arrive_min, depart_min, km)]."""
    pos, clock, total_km, late_min, wait_min = req.start, float(req.start_min), 0.0, 0.0, 0.0
    legs = []
    for s in order:
        km = _dist(pos, (s.x, s.y))
        total_km += km
        arrive = clock + km / req.speed_kmh * 60
        if s.earliest is not None and arrive < s.earliest:
            wait_min += s.earliest - arrive
            arrive = float(s.earliest)
        if s.latest is not None and arrive > s.latest:
            late_min += arrive - s.latest
        depart = arrive + req.service_min
        legs.append((s, arrive, depart, km))
        pos, clock = (s.x, s.y), depart
    if req.return_home:
        km = _dist(pos, req.start)
        total_km += km
        clock += km / req.speed_kmh * 60
    # Primary: avoid lateness; then travel; small penalty for waiting.
    score = late_min * 10 + total_km + wait_min * 0.05
    return score, legs, total_km, clock, late_min


def optimize(req: Request) -> list[Stop]:
    stops = req.stops
    if len(stops) <= 8:
        return list(min(itertools.permutations(stops),
                        key=lambda o: _evaluate(req, list(o))[0]))
    # Nearest neighbour + 2-opt for larger lists.
    remaining, order, pos = list(stops), [], req.start
    while remaining:
        nxt = min(remaining, key=lambda s: _dist(pos, (s.x, s.y)))
        order.append(nxt); remaining.remove(nxt); pos = (nxt.x, nxt.y)
    improved = True
    while improved:
        improved = False
        best = _evaluate(req, order)[0]
        for i in range(len(order) - 1):
            for j in range(i + 1, len(order)):
                cand = order[:i] + order[i:j + 1][::-1] + order[j + 1:]
                if _evaluate(req, cand)[0] < best - 1e-9:
                    order, best, improved = cand, _evaluate(req, cand)[0], True
    return order


COST_PER_KM, COST_PER_STOP = 0.80, 2.00  # fuel/wear + wrapping/handling


def run_specialist_task(text: str) -> str:
    """Entry point called by agent.py. Always returns structured markdown."""
    if not text or re.search(r"^\s*(help|hi|hello|what can you do)\b", text, re.I):
        return ("🎅 **SantaRoute Agent** — I optimize multi-stop gift-delivery "
                "routes: stop order, arrival times, time-window checks, cost "
                "vs budget, and a packing checklist.\n\n"
                f"Try: `{EXAMPLE_PROMPT}`\n\n"
                "Coordinates are km on a local grid `(x,y)`; add `by HH:MM`, "
                "`between HH:MM-HH:MM`, `budget $N`, `N min per stop`, "
                "`speed N km/h`, or `return home` as needed.")
    req = parse_request(text)
    if not req.stops:
        return ("⚠️ I couldn't find any delivery stops. Name each recipient, "
                "ideally with grid coordinates and a deadline.\n\n"
                f"Example: `{EXAMPLE_PROMPT}`")
    order = optimize(req)
    _, legs, total_km, finish, late = _evaluate(req, order)
    cost = total_km * COST_PER_KM + len(order) * COST_PER_STOP

    out = [f"🎅 **SantaRoute plan** — {len(order)} stops from "
           f"{req.start_name}, leaving {_fmt(req.start_min)}", ""]
    out.append("| # | Stop | Arrive | Window | Leg km |")
    out.append("|---|------|--------|--------|--------|")
    for i, (s, arr, _dep, km) in enumerate(legs, 1):
        win = (f"{_fmt(s.earliest) if s.earliest else '…'}–"
               f"{_fmt(s.latest) if s.latest else '…'}")
        flag = " ⚠️ late" if s.latest is not None and arr > s.latest else ""
        out.append(f"| {i} | {s.name} | {_fmt(arr)}{flag} | {win} | {km:.1f} |")
    out += ["",
            f"- **Route:** {req.start_name} → " + " → ".join(s.name for s in order)
            + (f" → {req.start_name}" if req.return_home else ""),
            f"- **Distance:** {total_km:.1f} km · **Finish:** {_fmt(finish)} · "
            f"**Est. cost:** ${cost:.2f} "
            f"(${COST_PER_KM:.2f}/km + ${COST_PER_STOP:.2f}/stop)"]
    if req.budget is not None:
        out.append(f"- **Budget:** ${req.budget:.2f} — "
                   + (f"✅ ${req.budget - cost:.2f} under" if cost <= req.budget
                      else f"❌ ${cost - req.budget:.2f} over; drop a stop, "
                           "combine nearby drops, or raise the budget"))
    if late:
        out.append(f"- ⚠️ **{late:.0f} min of lateness** remains even in the "
                   "best order — leave earlier or relax a deadline.")
    if req.coords_assumed:
        out.append("- ℹ️ Some stops had no `(x,y)` coordinates, so their "
                   "positions are estimated — add coordinates for exact routing.")
    out += ["", "**Checklist:** " + " · ".join(
        f"☐ {s.name}'s gift" for s in order) + " · ☐ tape/cards · ☐ phone charger"]
    return "\n".join(out)


# ---- Agent Chat Protocol adapter (hosted) ----
import asyncio
from datetime import datetime, timezone
from uuid import uuid4

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement, ChatMessage, EndSessionContent, TextContent,
    chat_protocol_spec,
)

agent = Agent(name="SantaRoute Agent")
protocol = Protocol(spec=chat_protocol_spec)


@protocol.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(
        timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = "".join(c.text for c in msg.content if isinstance(c, TextContent))
    try:
        reply = await asyncio.wait_for(
            asyncio.to_thread(run_specialist_task, text), timeout=15)
    except Exception as exc:
        reply = f"SantaRoute hit a snag ({type(exc).__name__}). Try: {EXAMPLE_PROMPT}"
    await ctx.send(sender, ChatMessage(
        timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
        content=[TextContent(type="text", text=reply),
                 EndSessionContent(type="end-session")]))


@protocol.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.info(f"ack from {sender}")


agent.include(protocol, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
