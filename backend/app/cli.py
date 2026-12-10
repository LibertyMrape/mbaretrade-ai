"""Play against MbareTrade AI in the terminal (mock mode by default).

    cd backend
    python -m app.cli MB01 seller            # agent sells potatoes and opens
    python -m app.cli MB02 buyer --you-open  # you (the seller) speak first

You play the opponent. Type /quit to leave.
"""

from __future__ import annotations

import argparse
import uuid
from pathlib import Path

from app.domain.negotiation.state import Status
from app.domain.trading.brief import Role, load_briefs
from app.services.dialogue.agent import NegotiationAgent

REPO_ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Negotiate against MbareTrade AI (mock mode).")
    ap.add_argument("scenario", help="MB01..MB10")
    ap.add_argument("agent_role", choices=["buyer", "seller"], help="the AGENT's role; you take the other")
    ap.add_argument("--you-open", action="store_true", help="you send the first message")
    ap.add_argument("--briefs", default=str(REPO_ROOT / "practice_briefs.json"))
    args = ap.parse_args(argv)

    scenario = load_briefs(args.briefs).scenarios[args.scenario.upper()]
    agent = NegotiationAgent(scenario.brief_for(Role(args.agent_role)))
    print(
        f"{scenario.item} per {scenario.unit} in {scenario.currency.value}. "
        f"Market {scenario.market_low}-{scenario.market_high}. The agent is the {args.agent_role}.\n"
    )
    if not args.you_open:
        print("AGENT:", agent.open().text)
    while agent.state.status is Status.ACTIVE:
        try:
            text = input("YOU  : ").strip()
        except EOFError:
            break
        if text == "/quit":
            break
        if text:
            print("AGENT:", agent.respond(uuid.uuid4().hex, text).text)
    print(f"\n[status: {agent.state.status.value}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
