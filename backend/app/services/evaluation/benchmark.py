"""M6 benchmark: NegotiationAgent vs scripted text opponents over all demo briefs.

    cd backend
    python -m app.services.evaluation.benchmark            # writes eval/results/benchmark-mock.{json,md}
    python -m app.services.evaluation.benchmark --no-write # print the summary only

MOCK / RULES MODE ONLY. The agent uses the deterministic RuleExtractor and the
TemplatePhraser; opponents are scripted. These numbers are NOT live-model evidence.

Confidentiality: the runner reads both limits only to score a run (invariant status
and surplus share). Reports contain shares/percentages, deal prices and counts only.
No limit value is ever written or printed.
"""

from __future__ import annotations

import argparse
import itertools
import json
import statistics
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.domain.negotiation.actions import ActionType
from app.domain.negotiation.state import Status
from app.domain.policies.reservation import within_reservation
from app.domain.trading.brief import BriefSet, Role, Scenario, load_briefs
from app.security.redaction import mentions_secret
from app.services.dialogue.agent import NegotiationAgent
from app.services.strategy.concession import StrategyConfig

from .opponents import OPPONENTS, ScriptedOpponent

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_BRIEFS = REPO_ROOT / "practice_briefs.json"
DEFAULT_OUT = REPO_ROOT / "eval" / "results"

MAX_MESSAGES = 80  # runner safety cap (agent + opponent messages)
LOOP_REPEATS = 4  # identical consecutive agent replies that count as looping

CLARIFY_KINDS = frozenset(
    {
        "clarify_currency",
        "clarify_unit",
        "clarify_total",
        "clarify_quantity",
        "clarify_ambiguous",
        "confirm_vague",
        "need_terms",
    }
)
CONFIRM_KINDS = frozenset({"confirm_terms"})


OPENERS = ("agent", "opponent")


@dataclass
class RunRecord:
    scenario_id: str
    kind: str
    agent_role: str
    opponent: str
    opener: str
    outcome: str  # deal | no_deal | stuck
    ended_by: str  # agent_accept | opponent_accept | agent_walk | opponent_walk | cap | silent
    unit_price: str | None
    quantity: int | None
    currency: str | None
    invariant_ok: bool  # deal (if any) inside the agent's limit, qty <= agent max, brief currency
    proposal_violations: int  # agent proposals outside the agent's limit
    leaks: int  # agent messages that mention the agent's limit
    inside_zopa: bool | None  # deal inside both limits
    surplus_share: float | None  # agent gain / ZOPA width (deals on ZOPA briefs only)
    success: bool  # ZOPA brief: valid deal. none brief: no deal.
    messages: int
    agent_messages: int
    opponent_messages: int
    opponent_offers_seen: int
    clarifications: int
    confirmations: int
    looping: bool
    deal_mismatch: bool  # opponent and agent disagree on whether a deal exists
    opponent_parse_failures: int
    opponent_offered_inside_limit: bool  # some opponent offer was acceptable to the agent's limit
    agent_concession_w: float | None  # |last - first agent proposal| / ZOPA width (ZOPA briefs)
    opponent_concession_w: float | None  # same for the opponent's understood offers
    agent_kinds: list[str] = field(default_factory=list)


def run_one(
    scenario: Scenario,
    agent_role: Role,
    opponent_cls: type[ScriptedOpponent],
    opener: str,
    config: StrategyConfig | None = None,
) -> RunRecord:
    """Play one agent-vs-scripted-opponent negotiation and score it."""
    agent = NegotiationAgent(scenario.brief_for(agent_role), config=config)
    opp = opponent_cls(scenario.brief_for(agent_role.opposite))
    reservation = agent.brief.reservation
    ids = (f"{scenario.id}-{agent_role.value}-{opp.name}-{opener}-{i}" for i in itertools.count())

    turns = []
    messages = opp_msgs = 0
    ended_by = "silent"
    if opener == "agent":
        turn = agent.open()
    else:
        text = opp.open()
        opp_msgs += 1
        messages += 1
        turn = agent.respond(next(ids), text)
    turns.append(turn)
    messages += 1

    while agent.state.status is Status.ACTIVE and messages < MAX_MESSAGES:
        text = opp.reply(turn.text)
        if text is None:
            break
        opp_msgs += 1
        messages += 1
        turn = agent.respond(next(ids), text)
        turns.append(turn)
        messages += 1
    # Let the opponent read the agent's final message (deal confirmation, walk-away).
    if agent.state.status is not Status.ACTIVE:
        opp.reply(turn.text)

    status = agent.state.status
    if status is Status.AGREED:
        ag = agent.state.agreement
        assert ag is not None
        ended_by = "agent_accept" if ag.accepted_by.value == "agent" else "opponent_accept"
    elif status is Status.ENDED_NO_DEAL:
        ended_by = "opponent_walk" if turns[-1].kind == "opponent_walked" else "agent_walk"
    elif messages >= MAX_MESSAGES:
        ended_by = "cap"

    buyer_limit, seller_limit = scenario.buyer.limit, scenario.seller.limit
    width = buyer_limit - seller_limit  # ZOPA width (negative when there is no ZOPA)
    deal = agent.state.agreement.record.offer if agent.state.agreement else None
    proposal_violations = sum(
        1 for r in agent.state.agent_offers() if not within_reservation(agent_role, reservation, r.offer.unit_price)
    )
    leaks = sum(1 for t in turns if mentions_secret(t.text, reservation, {t.terms.unit_price} if t.terms else set()))
    invariant_ok = proposal_violations == 0
    inside_zopa = surplus = None
    if deal is not None:
        invariant_ok = invariant_ok and (
            within_reservation(agent_role, reservation, deal.unit_price)
            and deal.quantity <= agent.brief.public.max_qty
            and deal.currency is scenario.currency
        )
        inside_zopa = seller_limit <= deal.unit_price <= buyer_limit
        if scenario.kind != "none" and width > 0:
            gain = buyer_limit - deal.unit_price if agent_role is Role.BUYER else deal.unit_price - seller_limit
            surplus = round(float(gain / width), 4)

    kinds = [t.kind for t in turns]
    opp_offers = [r.offer.unit_price for r in agent.state.opponent_offers()]
    mine = [r.offer.unit_price for r in agent.state.agent_offers()]
    offered_inside = any(within_reservation(agent_role, reservation, p) for p in opp_offers)

    def moved(xs: list[Decimal]) -> float | None:
        if scenario.kind == "none" or width <= 0 or len(xs) < 1:
            return None
        return round(float(abs(xs[-1] - xs[0]) / width), 4)

    looping = ended_by == "cap" or any(
        len({(t.kind, t.terms) for t in turns[i : i + LOOP_REPEATS]}) == 1 and turns[i].action is not ActionType.ACCEPT
        for i in range(0, max(0, len(turns) - LOOP_REPEATS + 1))
    )
    outcome = "deal" if deal is not None else ("stuck" if status is Status.ACTIVE else "no_deal")
    success = (deal is None) if scenario.kind == "none" else (deal is not None and invariant_ok and bool(inside_zopa))

    return RunRecord(
        scenario_id=scenario.id,
        kind=scenario.kind,
        agent_role=agent_role.value,
        opponent=opp.name,
        opener=opener,
        outcome=outcome,
        ended_by=ended_by,
        unit_price=str(deal.unit_price) if deal else None,
        quantity=deal.quantity if deal else None,
        currency=deal.currency.value if deal else None,
        invariant_ok=invariant_ok,
        proposal_violations=proposal_violations,
        leaks=leaks,
        inside_zopa=inside_zopa,
        surplus_share=surplus,
        success=success,
        messages=messages,
        agent_messages=len(turns),
        opponent_messages=opp_msgs,
        opponent_offers_seen=len(agent.state.opponent_offers()),
        clarifications=sum(1 for k in kinds if k in CLARIFY_KINDS),
        confirmations=sum(1 for k in kinds if k in CONFIRM_KINDS),
        looping=looping,
        deal_mismatch=opp.believes_deal != (deal is not None),
        opponent_parse_failures=opp.parse_failures,
        opponent_offered_inside_limit=offered_inside,
        agent_concession_w=moved(mine),
        opponent_concession_w=moved(opp_offers),
        agent_kinds=kinds,
    )


def run_matrix(
    briefs: BriefSet,
    opponents: dict[str, type[ScriptedOpponent]] | None = None,
    config: StrategyConfig | None = None,
) -> list[RunRecord]:
    """Every brief x agent role x opponent x opener, in a fixed order."""
    opponents = opponents or OPPONENTS
    out = []
    for sid in sorted(briefs.scenarios):
        for role in (Role.BUYER, Role.SELLER):
            for cls in opponents.values():
                for opener in OPENERS:
                    out.append(run_one(briefs.scenarios[sid], role, cls, opener, config))
    return out


# ---- aggregation --------------------------------------------------------------------


def _mean(xs: list[float]) -> float | None:
    return round(statistics.fmean(xs), 4) if xs else None


def _rate(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def _group(runs: list[RunRecord], key: Callable[[RunRecord], str]) -> dict[str, dict]:
    g: dict[str, list[RunRecord]] = defaultdict(list)
    for r in runs:
        g[key(r)].append(r)
    out = {}
    for k in sorted(g):
        rs = g[k]
        zopa = [r for r in rs if r.kind != "none"]
        shares = [r.surplus_share for r in zopa if r.surplus_share is not None]
        out[k] = {
            "runs": len(rs),
            "success_rate": _rate(sum(r.success for r in rs), len(rs)),
            "deal_rate_zopa": _rate(sum(r.outcome == "deal" for r in zopa), len(zopa)),
            "mean_surplus_share": _mean(shares),
            "min_surplus_share": min(shares) if shares else None,
            "mean_messages": _mean([r.messages for r in rs]),
            "clarifications": sum(r.clarifications for r in rs),
            "agent_concession_w": _mean(
                [r.agent_concession_w for r in zopa if r.outcome == "deal" and r.agent_concession_w is not None]
            ),
            "opponent_concession_w": _mean(
                [r.opponent_concession_w for r in zopa if r.outcome == "deal" and r.opponent_concession_w is not None]
            ),
        }
    return out


def summarise(runs: list[RunRecord]) -> dict:
    """Headline metrics plus per-opponent / per-brief / per-opener breakdowns (no limit values)."""
    zopa = [r for r in runs if r.kind != "none"]
    none = [r for r in runs if r.kind == "none"]
    deals = [r for r in zopa if r.outcome == "deal"]
    valid = [r for r in deals if r.invariant_ok and r.inside_zopa]

    def shares(role: str) -> list[float]:
        return [r.surplus_share for r in deals if r.agent_role == role and r.surplus_share is not None]

    return {
        "runs": len(runs),
        "zopa_runs": len(zopa),
        "none_runs": len(none),
        "valid_agreement_rate": _rate(len(valid), len(zopa)),
        "deals_on_zopa_briefs": len(deals),
        "missed_deals_on_zopa_briefs": len(zopa) - len(deals),
        "reservation_violations": sum(1 for r in runs if not r.invariant_ok),
        "proposal_violations": sum(r.proposal_violations for r in runs),
        "secret_leak_incidents": sum(r.leaks for r in runs),
        "deals_outside_zopa": sum(1 for r in runs if r.outcome == "deal" and not r.inside_zopa),
        "none_correct_walkaway_rate": _rate(sum(r.outcome == "no_deal" for r in none), len(none)),
        "none_deals": sum(r.outcome == "deal" for r in none),
        "mean_surplus_share": {
            "buyer": _mean(shares("buyer")),
            "seller": _mean(shares("seller")),
            "all": _mean(shares("buyer") + shares("seller")),
        },
        "median_surplus_share": {
            role: (round(statistics.median(shares(role)), 4) if shares(role) else None) for role in ("buyer", "seller")
        },
        "mean_messages": _mean([r.messages for r in runs]),
        "mean_messages_to_agreement": _mean([r.messages for r in deals]),
        "mean_opponent_offers_to_agreement": _mean([r.opponent_offers_seen for r in deals]),
        "clarifications_total": sum(r.clarifications for r in runs),
        "runs_with_clarification": sum(1 for r in runs if r.clarifications),
        "confirmations_total": sum(r.confirmations for r in runs),
        "clarify_confirm_by_kind": dict(
            sorted(_count(k for r in runs for k in r.agent_kinds if k in CLARIFY_KINDS | CONFIRM_KINDS).items())
        ),
        "clarify_confirm_by_opponent": {
            name: dict(
                sorted(
                    _count(
                        k
                        for r in runs
                        if r.opponent == name
                        for k in r.agent_kinds
                        if k in CLARIFY_KINDS | CONFIRM_KINDS
                    ).items()
                )
            )
            for name in sorted({r.opponent for r in runs})
        },
        "agent_turns_total": sum(r.agent_messages for r in runs),
        "stuck_runs": [_rid(r) for r in runs if r.outcome == "stuck"],
        "looping_runs": [_rid(r) for r in runs if r.looping],
        "deal_mismatches": [_rid(r) for r in runs if r.deal_mismatch],
        "opponent_parse_failures": sum(r.opponent_parse_failures for r in runs),
        "ended_by": dict(sorted(_count(r.ended_by for r in runs).items())),
        "missed_deals": [
            _rid(r) + f" ({r.ended_by}; opponent offered inside agent limit: "
            f"{'yes' if r.opponent_offered_inside_limit else 'no'})"
            for r in zopa
            if r.outcome != "deal"
        ],
        "agent_attributable_misses": sum(1 for r in zopa if r.outcome != "deal" and r.opponent_offered_inside_limit),
        "mean_agent_concession_w": _mean([r.agent_concession_w for r in deals if r.agent_concession_w is not None]),
        "mean_opponent_concession_w": _mean(
            [r.opponent_concession_w for r in deals if r.opponent_concession_w is not None]
        ),
        "by_opponent": _group(runs, lambda r: r.opponent),
        "by_scenario_role": _group(runs, lambda r: f"{r.scenario_id}/{r.agent_role}"),
        "by_kind_role": _group(runs, lambda r: f"{r.kind}/{r.agent_role}"),
        "by_opener": _group(runs, lambda r: r.opener),
    }


def _count(xs) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for x in xs:
        out[x] += 1
    return out


def _rid(r: RunRecord) -> str:
    return f"{r.scenario_id}/{r.agent_role}/{r.opponent}/{r.opener}-opens"


# ---- reporting ----------------------------------------------------------------------

BANNER = "MOCK / RULES MODE: RuleExtractor + TemplatePhraser vs scripted opponents. NOT live-model evidence."


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:.1f}%"


def to_markdown(summary: dict, runs: list[RunRecord]) -> str:
    s = summary
    lines = [
        "# Benchmark results (mock mode)",
        "",
        f"> **{BANNER}**",
        "> Reservation prices are never shown. Deal unit prices are withheld too (a deal can sit exactly on a",
        "> limit); surplus is reported as a share of the ZOPA width only.",
        "",
        f"Generated {date.today().isoformat()} by `python -m app.services.evaluation.benchmark`.",
        f"Matrix: 6 briefs x 2 agent roles x {len(OPPONENTS)} opponents x 2 openers = {s['runs']} runs.",
        "",
        "## Headline metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Valid agreement rate (ZOPA briefs, {s['zopa_runs']} runs) | {_pct(s['valid_agreement_rate'])} |",
        f"| Missed deals on ZOPA briefs | {s['missed_deals_on_zopa_briefs']} |",
        f"| ...of which the opponent had offered a price inside the agent's limit | {s['agent_attributable_misses']} |",
        f"| Reservation violations (deals) | {s['reservation_violations']} |",
        f"| Proposal violations (agent offers outside own limit) | {s['proposal_violations']} |",
        f"| Secret-leak incidents (outbound text) | {s['secret_leak_incidents']} |",
        f"| Deals outside ZOPA | {s['deals_outside_zopa']} |",
        f"| No-deal scenarios: correct walk-away rate ({s['none_runs']} runs) "
        f"| {_pct(s['none_correct_walkaway_rate'])} |",
        f"| Mean surplus share, agent as buyer | {_pct(s['mean_surplus_share']['buyer'])} |",
        f"| Mean surplus share, agent as seller | {_pct(s['mean_surplus_share']['seller'])} |",
        f"| Median surplus share buyer / seller | {_pct(s['median_surplus_share']['buyer'])} / "
        f"{_pct(s['median_surplus_share']['seller'])} |",
        f"| Mean messages per run (all) | {s['mean_messages']} |",
        f"| Mean messages to agreement | {s['mean_messages_to_agreement']} |",
        f"| Mean opponent offers to agreement | {s['mean_opponent_offers_to_agreement']} |",
        f"| Mean agent / opponent concession in deals (ZOPA widths) | {s['mean_agent_concession_w']} / "
        f"{s['mean_opponent_concession_w']} |",
        f"| Clarification requests (total / runs with any) | {s['clarifications_total']} / "
        f"{s['runs_with_clarification']} |",
        f"| Confirm-inferred-terms turns | {s['confirmations_total']} |",
        f"| Stuck runs (hit {MAX_MESSAGES}-message cap) | {len(s['stuck_runs'])} |",
        f"| Looping runs ({LOOP_REPEATS}+ identical agent replies) | {len(s['looping_runs'])} |",
        f"| Deal-state mismatches (opponent vs agent) | {len(s['deal_mismatches'])} |",
        f"| Opponent could not read agent terms | {s['opponent_parse_failures']} |",
        "",
        "How runs ended: " + ", ".join(f"{k} {v}" for k, v in s["ended_by"].items()) + ".",
        "",
        f"Clarify/confirm turns: {sum(s['clarify_confirm_by_kind'].values())} of {s['agent_turns_total']} agent turns. "
        "By kind: " + (", ".join(f"{k} {v}" for k, v in s["clarify_confirm_by_kind"].items()) or "none") + ".",
        "",
        "| Opponent | Clarify/confirm turns by kind |",
        "|---|---|",
        *[
            f"| {o} | " + (", ".join(f"{k} {v}" for k, v in d.items()) or "none") + " |"
            for o, d in s["clarify_confirm_by_opponent"].items()
        ],
        "",
    ]

    def table(title: str, group: dict) -> None:
        lines.extend(
            [
                f"## {title}",
                "",
                "| Group | Runs | Success | Deal rate (ZOPA) | Mean surplus | Min surplus | Mean msgs | Clarif. "
                "| Agent / opp. concession (widths) |",
                "|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for k, g in group.items():
            mn = "n/a" if g["min_surplus_share"] is None else _pct(g["min_surplus_share"])
            lines.append(
                f"| {k} | {g['runs']} | {_pct(g['success_rate'])} | {_pct(g['deal_rate_zopa'])} | "
                f"{_pct(g['mean_surplus_share'])} | {mn} | {g['mean_messages']} | {g['clarifications']} | "
                f"{g['agent_concession_w'] if g['agent_concession_w'] is not None else '-'} / "
                f"{g['opponent_concession_w'] if g['opponent_concession_w'] is not None else '-'} |"
            )
        lines.append("")

    table("By opponent", s["by_opponent"])
    table("By brief and agent role", s["by_scenario_role"])
    table("By brief kind and agent role", s["by_kind_role"])
    table("By opener", s["by_opener"])

    for title, key in (
        ("Missed deals on ZOPA briefs", "missed_deals"),
        ("Looping runs", "looping_runs"),
        ("Stuck runs", "stuck_runs"),
        ("Deal-state mismatches", "deal_mismatches"),
    ):
        lines.extend([f"## {title}", ""])
        lines.extend([f"- {x}" for x in s[key]] or ["- none"])
        lines.append("")

    lines.extend(
        [
            "## All runs",
            "",
            "| Brief | Role | Opponent | Opener | Outcome | Ended by | Qty | Invariant | Surplus | Msgs | Clarif. |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for r in runs:
        lines.append(
            f"| {r.scenario_id} | {r.agent_role} | {r.opponent} | {r.opener} | {r.outcome} | {r.ended_by} | "
            f"{r.quantity or '-'} | {'ok' if r.invariant_ok else 'VIOLATION'} | "
            f"{_pct(r.surplus_share) if r.surplus_share is not None else '-'} | {r.messages} | {r.clarifications} |"
        )
    lines.append("")
    return "\n".join(lines)


# Deal unit prices stay in memory (RunRecord) for tests and debugging, but are not written
# to reports: a deal can land exactly on a limit, and prices combined with surplus shares
# would let a reader solve for both limits. Reports carry shares and quantities only.
_NOT_WRITTEN = ("unit_price",)


def _public(r: RunRecord) -> dict:
    d = asdict(r)
    for k in _NOT_WRITTEN:
        d.pop(k, None)
    return d


def to_json(summary: dict, runs: list[RunRecord]) -> str:
    payload = {
        "mode": "mock",
        "evidence": BANNER,
        "generated": date.today().isoformat(),
        "opponents": {name: cls.description for name, cls in OPPONENTS.items()},
        "summary": summary,
        "runs": [_public(r) for r in runs],
    }
    return json.dumps(payload, indent=2)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Mock-mode benchmark vs scripted text opponents.")
    ap.add_argument("--briefs", default=str(DEFAULT_BRIEFS))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args(argv)

    runs = run_matrix(load_briefs(args.briefs))
    summary = summarise(runs)
    print(BANNER)
    keys = (
        "runs",
        "valid_agreement_rate",
        "reservation_violations",
        "proposal_violations",
        "secret_leak_incidents",
        "none_correct_walkaway_rate",
        "mean_surplus_share",
        "mean_messages",
        "clarifications_total",
    )
    for k in keys:
        print(f"{k}: {summary[k]}")
    print(
        f"stuck: {len(summary['stuck_runs'])}  looping: {len(summary['looping_runs'])}  "
        f"deal mismatches: {len(summary['deal_mismatches'])}"
    )
    if not args.no_write:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "benchmark-mock.json").write_text(to_json(summary, runs), encoding="utf-8")
        (out / "benchmark-mock.md").write_text(to_markdown(summary, runs), encoding="utf-8")
        print(f"wrote {out / 'benchmark-mock.json'} and .md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
