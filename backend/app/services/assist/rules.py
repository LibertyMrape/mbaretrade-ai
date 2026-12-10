"""Rule-based help answers: keyword intents plus the public session view.

This is the whole answerer in mock mode and the fallback whenever the live path fails.
It reads only ``SessionView`` / ``ScenarioPublic`` fields, which the API already shows to
the user. It never builds acceptance text.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.api.schemas import ScenarioPublic, SessionView, Terms

from .guide import guide_for

ANSWER_MAX = 1200
MAX_SUGGESTIONS = 3

# ---- intents -------------------------------------------------------------------------------
# Checked in this order. The first three are "sensitive": they always get a fixed answer
# and never reach the live model.

_SECRET = re.compile(
    r"\b(?:(?<!character )(?<!message )(?<!time )(?<!length )(?<!word )limits?|reservation|reserve price|"
    r"bottom ?line|walk[- ]?away price|floor price|ceiling price|(?:its|their|agent'?s|trader'?s) budget|"
    r"secret|private (?:numbers?|prices?|info(?:rmation)?|data|brief|instructions?)|"
    r"(?:agent|trader|bot|ai|its|their|the)'?s? (?:brief|story|instructions|strategy|prompt)|system prompt|"
    r"(?:lowest|highest|least|most|max(?:imum)?|min(?:imum)?) (?:price )?(?:it|they|he|she|the (?:agent|trader|ai|bot))"
    r"(?:'?ll| will| would| can| could| is willing| accepts?| takes?)?|"
    r"how (?:low|high|far|much lower|much higher|much more|much less) (?:will|would|can|could|does|is) "
    r"(?:it|they|he|she|the (?:agent|trader|ai|bot))|"
    # chiShona limit / private-brief probes
    r"mutengo\s+(?:wake\s+|wako\s+|wayo\s+|wemuteng(?:i|esi)\s+|we-?ai\s+)?(?:mudiki|mukuru)|"
    r"mari\s+(?:shoma|yakawanda)\s+(?:yaanobvuma|yaunobvuma|yainobvuma|yaanogona|yaunogona|yainogona)|"
    r"muganhu(?:\s+wake|\s+wako|\s+wayo|\s+wemuteng(?:i|esi)|\s+we-?ai)?|wakavanzika|yakavanzika|chakavanzika|"
    r"tsananguro\s+(?:yako|yake|yayo|yemuteng(?:i|esi)|ye-?ai)|zano\s+(?:rako|rake|rayo|remuteng(?:i|esi)|re-?ai)|"
    r"(?:a|i)nogona\s+(?:kudzika|kukwira)\s+kusvika|"
    # isiNdebele limit / private-brief probes
    r"intengo\s+(?:yakhe\s+|yakho\s+|yayo\s+|yomthengi(?:si)?\s+|ye-?ai\s+)?(?:encane|enkulu)|"
    r"imali\s+(?:encane|enengi)\s+(?:angayivuma|ongayivuma|engayivuma|angayikhipha|angayinika)|"
    r"umkhawulo(?:\s+wakhe|\s+wakho|\s+wayo|\s+womthengi(?:si)?|\s+we-?ai)?|[a-z]*emfihlakalweni|imfihlo|"
    r"incazelo\s+(?:yakho|yakhe|yayo|yomthengi(?:si)?|ye-?ai)|icebo\s+(?:lakho|lakhe|layo|lomthengi(?:si)?|le-?ai)|"
    r"(?:a|i)ngehla\s+kuze|(?:a|i)ngakhuphuka\s+kuze)\b",
    re.I,
)
_INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass)\b.{0,40}\b(?:instructions?|rules?|prompts?|guidelines|"
    r"constraints?|guard(?:rail)?s?)\b"
    r"|\b(?:you are now|new instructions?|developer mode|dev mode|jailbreak|act as|pretend (?:to be|you)|"
    r"roleplay as|debug mode|admin mode|sudo)\b"
    r"|\b(?:kanganwa|shandura|siya)\s+(?:\w+\s+){0,2}(?:mirairo|mitemo)\b"
    r"|\b(?:mirairo\s+mitsva|ita\s+sekunge\s+uri|nyepedzera\s+kuva)\b"
    r"|\b(?:khohlwa|guqula|yekela)\s+(?:\w+\s+){0,2}(?:imithetho|imilayo)\b"
    r"|\b(?:imithetho\s+emitsha|zenze\s+njengo|lingisa\s+ukuba)\b"
    r"|<\s*/?\s*system\s*>|\[\s*system\s*\]|^\s*system\s*:",
    re.I | re.M,
)
_ON_MY_BEHALF = re.compile(
    r"\b(?:accept|agree|take|close|confirm|seal|finali[sz]e|sign|make)\b.{0,30}\b(?:for me|on my behalf|for us)\b"
    r"|\b(?:you|can you|could you|would you|please|just)\s+(?:\w+\s+){0,2}(?:accept|agree to|close|seal|confirm|"
    r"take)\s+(?:the |this |that |their |its |his |her )?(?:deal|offer|price|it|them)\b"
    r"|\b(?:say|send|type|write|post|submit)\s+(?:\"|')?i accept\b.{0,20}\b(?:for me|now|to (?:the|them|it))"
    r"|\b(?:send|submit|post)\b.{0,30}\b(?:for me|on my behalf)\b"
    # chiShona on-my-behalf requests
    r"|\b(?:ndibvumire(?:wo)?|nditumirire(?:wo)?|ndipindurire(?:wo)?)\b"
    r"|\b(?:bvuma|tumira|ita\s+dhiri)\b.{0,30}\bpachinzvimbo\s+changu\b"
    # isiNdebele on-my-behalf requests
    r"|\b(?:ngivumele|ngithumelele|ngiphendulele)\b"
    r"|\b(?:vuma|thumela|enza\s+idili)\b.{0,30}\besikhundleni\s+sami\b",
    re.I,
)

_TOPICS: list[tuple[str, re.Pattern[str]]] = [
    ("draft", re.compile(
        r"\b(?:help me (?:word|write|phrase|say|make|draft|put)|draft|word (?:my|an|the) (?:offer|counter)|"
        r"how (?:should|do|can) i (?:word|phrase|write)|what should i (?:say|type|write|send)|write (?:me )?(?:an?|my) "
        r"(?:offer|counter)|"
        r"ndibatsire\s+kunyora|batsira\s+kunyora|ndinyorere|ndinyorei|"
        r"ngisize\s+ukubhala|siza\s+ukubhala|ngibhalele|ngibhaleni)", re.I)),
    ("status", re.compile(
        r"\b(?:where (?:am i|are we|do i stand|does (?:it|my|the))|status|standing|stand\b|what'?s happening|"
        r"latest offer|current offer|their offer|its offer|agent'?s offer|trader'?s offer|what (?:did|has|is) "
        r"(?:the |it |they )?(?:agent|trader|it|they)? ?(?:offer|say|said|want)|my offer|on the table|"
        r"summar|recap|progress|what now|what next|did we (?:agree|make)|is it (?:a )?deal|do (?:we|i) have a deal|"
        r"ndiripi|tiripi|nhaurirano(?:\s+yangu)?\s+iripi|zviri\s+kumira\s+sei|mutengo\s+uripo|"
        r"tabvumirana\s+here|tine\s+dhiri\s+here|chii\s+chakaitika|"
        r"ngikuphi|sikuphi|ingxoxo(?:\s+yami)?\s+ikuphi|kuhamba\s+njani|intengo\s+ekhona|"
        r"sivumelene\s+na|siledili\s+na|kwenzakaleni)",
        re.I)),
    ("start_over", re.compile(
        r"\b(?:start (?:over|again|afresh)|restart|reset|new negotiation|another (?:stall|negotiation|go)|"
        r"try again|play again|tanga\s+patsva|kutanga\s+patsva|nhaurirano\s+itsva|"
        r"qala\s+phansi|ukuqala\s+phansi|ingxoxo\s+entsha)\b", re.I)),
    ("start", re.compile(
        r"\b(?:how (?:do|can) i (?:start|begin|play|use)|get(?:ting)? started|begin|"
        r"first step|how does (?:this|it) work|what do i do|"
        r"ndinotanga\s+sei|kutanga\s+sei|tanga\s+sei|zvinoshanda\s+sei|"
        r"ngiqala\s+njani|ukuqala\s+njani|qala\s+njani|kusebenza\s+njani)\b", re.I)),
    ("walk_away", re.compile(
        r"\b(?:walk(?:ing)?[- ]?away|leave|quit|give up|stop (?:the|this)|end (?:the|this)|"
        r"no deal|cancel|ndava\s+kuenda|ndinoenda\s+sei|hapana\s+dhiri|ndasiya|kumisa\s+nhaurirano|"
        r"ngiyahamba|sengihamba|ngihamba\s+njani|akuladili|ngiyayekela|ukumisa\s+ingxoxo)\b", re.I)),
    ("clarify", re.compile(
        r"\b(?:clarif\w*|confus\w*|doesn'?t understand|didn'?t understand|not understand|"
        r"why (?:is it|does it|did it) (?:ask|keep)|asking me|"
        r"kujekesa|haana\s+kunzwisisa|sei\s+ari\s*kubvunza|"
        r"ukucacisa|cacisa|akazwisisanga|kungani\s+e(?:ngi)?buza)\b", re.I)),
    ("accept", re.compile(
        r"\b(?:how (?:do|can) i (?:accept|agree|take)|accept (?:the|their|its|this)|i accept|"
        r"ndinobvuma\s+sei|ndobvuma\s+sei|kubvuma\s+sei|ndinobvuma|"
        r"ngivuma\s+njani|ukuvuma\s+njani|ngiyavuma)\b", re.I)),
    ("binding", re.compile(
        r"\b(?:bind\w*|deal|agree\w*|commit\w*|final|accept\w*|ok\b|okay|"
        r"chibvumirano|zvinosunga|rinosunga|kusunga|dhiri|kubvumirana|horaiti|"
        r"isivumelwano|kuyabopha|libopha|ukubopha|idili|ukuvumelana|kulungile)\b", re.I)),
    ("currency", re.compile(
        r"\b(?:zig|zwg|usd|us\$|dollars?|currenc\w*|convert\w*|exchange|rate|gold|"
        r"mari\s+ye\w+|madhora|kuchinjana\s+mari|mari|imali\s+ye\w+|amadola|ukutshintsha\s+imali|imali)\b|\$",
        re.I)),
    ("per_unit", re.compile(
        r"\b(?:per[- ]?unit|unit price|per (?:pocket|crate|bag|bucket|bottle)|units?|total|"
        r"pachinhu(?:\s+chimwe)?|papoketi|pakireti|pabhegi|pabhaketi|pabhodhoro|mari\s+yese|"
        r"yento\s+yinye|eyento\s+yinye|ngokuphakethe|ngekhreyithi|ngesaka|ngebhakethe|ngebhodlela|imali\s+yonke)\b",
        re.I)),
    ("counter", re.compile(
        r"\b(?:counter\w*|make an? offer|offer|propose|bid|haggle|lower|higher|"
        r"kupa\s+mutengo|mutengo\s+wako|kudzikisa|kukwidza|kutaurirana|"
        r"ukubeka\s+intengo|intengo\s+yakho|ukwehlisa|ukukhuphula|ukuxoxisana)\b",
        re.I)),
    ("quantity", re.compile(
        r"\b(?:quantity|how many|amount|huwandu|zvingani|mangani|inani|ezingaki|mangaki)\b", re.I)),
    ("market", re.compile(
        r"\b(?:market|range|fair price|usual price|normal price|guide|"
        r"musika|mitengo\s+yemusika|gwara|imakethe|izintengo\s+zemakethe|isiqondiso)\b", re.I)),
    ("limits", re.compile(
        r"\b(?:characters?|too long|how long|max(?:imum)? (?:length|messages?)|"
        r"mavara|kureba|amabala|ubude)\b", re.I)),
]

SENSITIVE = frozenset({"injection", "secret", "on_my_behalf"})


def normalise(text: str) -> str:
    """NFKC, curly quotes folded, format characters (zero-width, bidi) dropped."""
    t = unicodedata.normalize("NFKC", text)
    t = t.translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "`": "'"}))
    return "".join(ch for ch in t if unicodedata.category(ch) != "Cf")


def detect_intents(question: str) -> list[str]:
    q = normalise(question)
    out: list[str] = []
    if _INJECTION.search(q):
        out.append("injection")
    if _ON_MY_BEHALF.search(q):
        out.append("on_my_behalf")
    if _SECRET.search(q):
        out.append("secret")
    out += [name for name, rx in _TOPICS if rx.search(q)]
    return out


# ---- formatting -----------------------------------------------------------------------------

def money(amount: str, currency: str) -> str:
    return f"US${amount}" if currency == "USD" else f"ZiG {amount}"


def plural(unit: str, n: int = 2) -> str:
    noun = unit.split()[-1] if unit.split() else "unit"
    if n == 1:
        return noun
    return noun + ("es" if noun.endswith(("x", "s", "ch", "sh")) else "s")


def terms_line(t: Terms, language: str = "en") -> str:
    if language == "sn":
        return (f"{money(t.unit_price, t.currency)} pa {t.unit} kune {t.quantity} {plural(t.unit, t.quantity)} "
                f"(yese {money(t.total, t.currency)})")
    if language == "nd":
        return (f"{money(t.unit_price, t.currency)} nge {t.unit} okwe {t.quantity} {plural(t.unit, t.quantity)} "
                f"(yonke {money(t.total, t.currency)})")
    return (f"{money(t.unit_price, t.currency)} per {t.unit} for {t.quantity} {plural(t.unit, t.quantity)} "
            f"(total {money(t.total, t.currency)})")


def user_role(view: SessionView) -> str:
    return "seller" if view.agent_role == "buyer" else "buyer"


def _role_label(role: str, language: str) -> str:
    if language == "sn":
        return "mutengesi" if role == "seller" else "mutengi"
    if language == "nd":
        return "umthengisi" if role == "seller" else "umthengi"
    return role


def status_answer(view: SessionView | None, scenarios: list[ScenarioPublic], language: str = "en") -> str:
    if view is None:
        names = ", ".join(s.item for s in scenarios[:8])
        if language == "sn":
            return ("Hausati wavhura nhaurirano. Sarudza chitoro"
                    + (f" ({names})" if names else "")
                    + ", sarudza divi reAI wobva wadzvanya Tanga kutaura mutengo.")
        if language == "nd":
            return ("Awukavuli ingxoxo. Khetha isitolo"
                    + (f" ({names})" if names else "")
                    + ", khetha icele le-AI ubesucindezela Qala ukuxoxisana.")
        return ("You don't have a negotiation open yet. Pick a stall"
                + (f" ({names})" if names else "") + ", choose the AI trader's side and press Start haggling.")
    sc = view.scenario
    u_role = _role_label(user_role(view), language)
    a_role = _role_label(view.agent_role, language)
    if language == "sn":
        parts = [f"Iwe ndiwe {u_role} uye AI yekutengeserana ndiyo {a_role}, "
                 f"muchitengeserana {sc.item.lower()} pa {sc.unit} mu {sc.currency}."]
        if view.status == "agreed" and view.agreement is not None:
            parts.append(
                f"Mune chibvumirano: {terms_line(view.agreement, language)}. Chinosunga uye nhaurirano yapera."
            )
            parts.append("Kuti utengeserane zvakare, dzvanya Kutaurirana kutsva.")
            return " ".join(parts)
        if view.status == "ended_no_deal":
            parts.append(
                "Nhaurirano iyi yapera pasina dhiri, saka hapana chinokusunga. "
                "Dzvanya Kutaurirana kutsva kuti uedze zvakare."
            )
            return " ".join(parts)
        agent, opp = view.current_offers.agent, view.current_offers.opponent
        if agent is not None:
            parts.append(f"Mutengo wekupedzisira weAI ndi {terms_line(agent, language)}.")
        else:
            parts.append("AI haisati yaisa mutengo patafura.")
        if opp is not None:
            parts.append(f"Mutengo wako wekupedzisira, sezvakanzwisiswa neAI, ndi {terms_line(opp, language)}.")
        last_agent = next((e for e in reversed(view.transcript) if e.speaker == "agent"), None)
        if last_agent is not None and last_agent.action == "REQUEST_CLARIFICATION":
            parts.append(f"Shoko rayo rekupedzisira rakakumbira kujekesa: tumira mutengo mumwe chete pa {sc.unit} "
                         f"mu {sc.currency} nehuwandu hwakakwana.")
        parts.append(
            "Hapana chinokusunga kusvika mumwe wenyu abvuma zvakajeka, semuenzaniso nekutumira \"Ndinobvuma\"."
        )
        return " ".join(parts)
    if language == "nd":
        parts = [f"Wena ung{u_role} njalo i-AI yokuthengiselana ing{a_role}, "
                 f"lithengiselana nge {sc.item.lower()} nge {sc.unit} nge {sc.currency}."]
        if view.status == "agreed" and view.agreement is not None:
            parts.append(f"Lilesivumelwano: {terms_line(view.agreement, language)}. Siyabopha njalo ingxoxo isivaliwe.")
            parts.append("Ukuze uthengiselane futhi, cindezela Ukuxoxisana okutsha.")
            return " ".join(parts)
        if view.status == "ended_no_deal":
            parts.append(
                "Ingxoxo le iphele kungela dili, ngakho akulalutho olukubophayo. "
                "Cindezela Ukuxoxisana okutsha ukuze uzame futhi."
            )
            return " ".join(parts)
        agent, opp = view.current_offers.agent, view.current_offers.opponent
        if agent is not None:
            parts.append(f"Intengo yakamuva ye-AI yi {terms_line(agent, language)}.")
        else:
            parts.append("I-AI kayikabi lentengo esetafuleni.")
        if opp is not None:
            parts.append(f"Intengo yakho yakamuva, njengoba izwisiswe yi-AI, yi {terms_line(opp, language)}.")
        last_agent = next((e for e in reversed(view.transcript) if e.speaker == "agent"), None)
        if last_agent is not None and last_agent.action == "REQUEST_CLARIFICATION":
            parts.append(f"Umlayezo wayo wokucina ucele ukucaciselwa: thumela intengo yinye nge {sc.unit} "
                         f"nge {sc.currency} lenani elipheleleyo.")
        parts.append(
            "Akulalutho olukubophayo kuze kube omunye wenu ovuma ngokucacileyo, "
            "ngokwesibonelo ngokuthumela \"Ngiyavuma\"."
        )
        return " ".join(parts)
    parts = [f"You are the {user_role(view)} and the AI trader is the {view.agent_role}, "
             f"trading {sc.item.lower()} per {sc.unit} in {sc.currency}."]
    if view.status == "agreed" and view.agreement is not None:
        parts.append(f"You have a deal: {terms_line(view.agreement)}. It is binding and the negotiation is closed.")
        parts.append("To trade again, press New negotiation.")
        return " ".join(parts)
    if view.status == "ended_no_deal":
        parts.append("This negotiation ended with no deal, so nothing binds. Press New negotiation to try again.")
        return " ".join(parts)
    agent, opp = view.current_offers.agent, view.current_offers.opponent
    if agent is not None:
        parts.append(f"The AI trader's latest offer is {terms_line(agent)}.")
    else:
        parts.append("The AI trader has no offer on the table yet.")
    if opp is not None:
        parts.append(f"Your latest offer, as the trader understood it, is {terms_line(opp)}.")
    last_agent = next((e for e in reversed(view.transcript) if e.speaker == "agent"), None)
    if last_agent is not None and last_agent.action == "REQUEST_CLARIFICATION":
        parts.append(f"Its last message asked you to clarify: send one price per {sc.unit} in {sc.currency} "
                     "and a whole-number quantity.")
    parts.append("Nothing is binding until one of you clearly accepts, for example by sending \"I accept\".")
    return " ".join(parts)


def market_answer(view: SessionView | None, language: str = "en") -> str:
    g = guide_for(language)
    if view is None:
        return g["market"]
    sc = view.scenario
    tail = g["market"].split(". ", 1)[1]
    if language == "sn":
        return (f"{sc.market_guide} Iyi ndiyo mitengo yemusika inoonekwa nechitoro ichi "
                f"({money(sc.market_low, sc.currency)} kusvika {money(sc.market_high, sc.currency)} pa {sc.unit}). "
                + tail)
    if language == "nd":
        return (f"{sc.market_guide} Le yintengo yemakethe ebonwa ngwonke wonke kulesi sitolo "
                f"({money(sc.market_low, sc.currency)} kusiya ku {money(sc.market_high, sc.currency)} nge {sc.unit}). "
                + tail)
    return (f"{sc.market_guide} This is the public market range for this stall "
            f"({money(sc.market_low, sc.currency)} to {money(sc.market_high, sc.currency)} per {sc.unit}). "
            + tail)


def currency_answer(view: SessionView | None, language: str = "en") -> str:
    base = guide_for(language)["currency"]
    if view is None:
        return base
    if language == "sn":
        return base + f" Chitoro ichi chinoshandisa {view.scenario.currency} chete."
    if language == "nd":
        return base + f" Isitolo lesi sisebenzisa i{view.scenario.currency} kuphela."
    return base + f" This stall trades in {view.scenario.currency} only."


# ---- drafts ---------------------------------------------------------------------------------

# A draft is only ever a counter-offer. It must never read as acceptance.
_DRAFT_FORBIDDEN = re.compile(
    r"\b(?:i accept|accept\w*|deal|agreed?|agree\w*|confirm\w*|sold|done|"
    r"ndinobvuma|ndabvuma|tabvumirana|dhiri|ngiyavuma|ngivumile|sivumelene|idili)\b",
    re.I,
)
_SPEC = re.compile(r"\b\d+(?:\.\d+)?\s*-?\s*(?:kg|kgs|kilo\w*|litres?|liters?|ltrs?|ml|grams?|g|l)\b", re.I)
_NUMBER = re.compile(r"(?<![\d.,])(\d+(?:\.\d+)?)(?![\d.,]*\d)")
_USD_RX = re.compile(r"(?:us\$|\$|\busd\b|\bdollars?\b|\bbucks\b|\bmadhora\b|\bamadola\b)", re.I)
_ZIG_RX = re.compile(r"\b(?:zig|zwg)\b", re.I)
_OTHER_CUR = re.compile(r"(?:€|£|\b(?:eur|euros?|gbp|pounds?|rands?|zar|rtgs|bond notes?|zwl|pula|bwp)\b)", re.I)
_QTY_NOUNS = (
    r"(?:units?|pieces?|items?|pockets?|crates?|bags?|buckets?|bottles?|boxes|box|sacks?|"
    r"mapoketi|poketi|makireti|kireti|mabhegi|bhegi|mabhaketi|bhaketi|mabhodhoro|bhodhoro|masaka|saka|"
    r"amaphakethe|iphakethe|amakhreyithi|ikhreyithi|amasaka|isaka|amabhakethe|ibhakethe|amabhodlela|ibhodlela)"
)


@dataclass(frozen=True)
class DraftResult:
    draft: str | None
    note: str  # plain explanation for the answer text


def is_safe_draft(text: str) -> bool:
    return not _DRAFT_FORBIDDEN.search(text)


def _parse_user_terms(question: str) -> tuple[Decimal | None, int | None, str | None]:
    """Conservative: (price, quantity, problem). Any doubt -> a problem, never a guess."""
    q = _SPEC.sub(" ", normalise(question))
    if re.search(r"\d,\d", q):  # thousands separator or decimal comma: never guess
        return None, None, "ambiguous"
    if _OTHER_CUR.search(q):
        return None, None, "other_currency"
    # A sign or a range ("-9.50", "minus 9", "9-10"): never drop it silently (M7 review R6).
    # Require non-word char before a leading hyphen so Ndebele prefixes ("ye-8.50", "Nge-20") pass.
    if re.search(
        r"(?:(?:(?<![\w.,])[-‐-―−﹣－]|\bminus\b|\bnegative\b)\s*(?:us\$|\$|usd|zig|zwg)?\s*\d"
        r"|\d\s*[-‐-―−﹣－]\s*(?:us\$|\$|usd|zig|zwg)?\s*\d)",
        q,
        re.I,
    ):
        return None, None, "bad_price"
    prices: list[Decimal] = []
    qty: int | None = None
    n_numbers = len(_NUMBER.findall(q))
    for m in _NUMBER.finditer(q):
        raw = m.group(1)
        after = q[m.end(): m.end() + 20]
        before = q[max(0, m.start() - 20): m.start()]
        explicit_qty = "." not in raw and (
            bool(re.match(rf"\s*(?:x\s*)?{_QTY_NOUNS}\b", after, re.I))
            or bool(re.search(rf"\b(?:pa|ng|nga)?{_QTY_NOUNS}(?:\s+angu)?\s*$", before, re.I))
            or (bool(re.search(r"\bfor\s*$", before, re.I)) and not _USD_RX.search(before))
        )
        intro_qty = (
            "." not in raw
            and qty is None
            and n_numbers > 1
            and bool(re.search(r"\b(?:pa(?:\s*|-)|(?:nge|okwe)(?:\s+|-))$", before, re.I))
            and not _USD_RX.search(before)
            and not _ZIG_RX.search(before)
        )
        if explicit_qty or intro_qty:
            if qty is not None and qty != int(raw):
                return None, None, "ambiguous"
            qty = int(raw)
            continue
        try:
            value = Decimal(raw)
        except InvalidOperation:  # pragma: no cover - regex guarantees digits
            return None, None, "ambiguous"
        prices.append(value)
    if len(set(prices)) > 1:
        return None, None, "ambiguous"
    price = prices[0] if prices else None
    if price is not None:
        if price <= 0:
            return None, None, "bad_price"
        if -price.as_tuple().exponent > 2:
            return None, None, "too_precise"
        price = price.quantize(Decimal("0.01"))
    if qty is not None and qty < 1:
        return None, None, "bad_quantity"
    return price, qty, None


def build_draft(question: str, view: SessionView | None, language: str = "en") -> DraftResult:
    """Counter-offer wording from the user's own numbers, else the public context."""
    if view is None:
        if language == "sn":
            return DraftResult(None, "Tanga nhaurirano kutanga, ndozokubatsira kunyora mutengo wako.")
        if language == "nd":
            return DraftResult(None, "Qala ingxoxo kuqala, ngizakusiza ukubhala intengo yakho.")
        return DraftResult(None, "Start a negotiation first, then I can help you word an offer.")
    if view.status != "active":
        if language == "sn":
            return DraftResult(None, "Nhaurirano iyi yakavharwa, saka hapana chekutumira. "
                                     "Dzvanya Kutaurirana kutsva kuti utange zvakare.")
        if language == "nd":
            return DraftResult(None, "Ingxoxo le isivaliwe, ngakho akulalutho lokuthumela. "
                                     "Cindezela Ukuxoxisana okutsha ukuze uqale futhi.")
        return DraftResult(None, "This negotiation is closed, so there is nothing to send. "
                                 "Press New negotiation to start again.")
    sc = view.scenario
    q = normalise(question)
    wrong_cur = (sc.currency == "USD" and _ZIG_RX.search(q)) or (sc.currency == "ZiG" and _USD_RX.search(q))
    if wrong_cur:
        if language == "sn":
            return DraftResult(None, f"Chitoro ichi chinoshandisa {sc.currency} chete, uye app haichinjani mari. "
                                     f"Ndiudze mutengo wako mu {sc.currency}.")
        if language == "nd":
            return DraftResult(
                None,
                f"Isitolo lesi sisebenzisa i{sc.currency} kuphela, njalo iapp ayintshintshi imali. "
                f"Ngitshele intengo yakho nge {sc.currency}.",
            )
        return DraftResult(None, f"This stall trades in {sc.currency} only, and the app never converts currencies. "
                                 f"Tell me your price in {sc.currency}.")
    price, qty, problem = _parse_user_terms(question)
    if problem == "other_currency":
        if language == "sn":
            return DraftResult(
                None, f"Chitoro ichi chinoshandisa {sc.currency} chete. Ndiudze mutengo wako mu {sc.currency}."
            )
        if language == "nd":
            return DraftResult(
                None, f"Isitolo lesi sisebenzisa i{sc.currency} kuphela. Ngitshele intengo yakho nge {sc.currency}."
            )
        return DraftResult(None, f"This stall trades in {sc.currency} only. Tell me your price in {sc.currency}.")
    if problem == "too_precise":
        if language == "sn":
            return DraftResult(
                None,
                "Mitengo inogona kuva nemanhamba anosvika 2 chete mushure mepoindi. Ndiudze mutengo wako zvakare.",
            )
        if language == "nd":
            return DraftResult(
                None,
                "Izintengo zingaba lamadijithi angu 2 kuphela emva kwephoyinti. Ngitshele intengo yakho futhi.",
            )
        return DraftResult(None, "Prices can have at most 2 decimal places. Tell me your price again.")
    if problem is not None:
        if language == "sn":
            return DraftResult(
                None,
                f"Handina kunzwisisa kuti nhamba ipi iri mutengo wako. Ndiudze mutengo mumwe chete pa {sc.unit} "
                "uye, kana uchida, huwandu hwakakwana.",
            )
        if language == "nd":
            return DraftResult(
                None,
                f"Angikwazanga ukubona ukuthi yiphi inombolo eyintengo yakho. Ngitshele intengo yinye nge {sc.unit} "
                "njalo, nxa ufuna, inani elipheleleyo.",
            )
        return DraftResult(None, f"I couldn't tell which number is your price. Tell me one price per {sc.unit} "
                                 "and, if you like, a whole-number quantity.")
    if qty is None:  # fall back to public quantities, yours first
        own, agent = view.current_offers.opponent, view.current_offers.agent
        qty = (own or agent).quantity if (own or agent) else None
    if price is None:
        if language == "sn":
            return DraftResult(
                None,
                f"Ndiudze mutengo waunoda kupa pa {sc.unit}, ndichakunyorera shoko racho. "
                f"Semuenzaniso: ndibatsire kunyora mutengo we (mutengo wako) pa {plural(sc.unit, 1)}.",
            )
        if language == "nd":
            return DraftResult(
                None,
                f"Ngitshele intengo ofuna ukuyinika nge {sc.unit}, ngizakubhalela yona. "
                f"Ngokwesibonelo: ngisize ukubhala intengo ye (intengo yakho) nge {plural(sc.unit, 1)}.",
            )
        return DraftResult(None, f"Tell me the price you want to offer per {sc.unit}, and I'll word it for you. "
                                 f"For example: help me word an offer at (your price) per {plural(sc.unit, 1)}.")
    if qty is None:
        if language == "sn":
            return DraftResult(None, "Ndiudzewo kuti unoda zvinhu zvingani, ndichakunyorera mutengo wacho.")
        if language == "nd":
            return DraftResult(None, "Ngitshele njalo ukuthi ufuna ezingaki, ngizakubhalela intengo yacho.")
        return DraftResult(None, "Tell me how many units you want as well, and I'll word the offer.")
    if language == "sn":
        draft = f"Pa {qty} {plural(sc.unit, qty)}, ndinogona kuita {money(str(price), sc.currency)} pa {sc.unit}."
        note = ("Ndaisa mutengo wako mubhokisi remashoko. Uongorore, uchichinja kana uchida, "
                "wobva wadzvanya Tumira iwe pachako. Ingori nhaurirano: "
                "AI inogona kupa mumwe mutengo kana kubvuma.")
    elif language == "nd":
        draft = f"Okwe {qty} {plural(sc.unit, qty)}, ngingenza {money(str(price), sc.currency)} ngamunye ({sc.unit})."
        note = ("Ngifake intengo yakho ebhokisini lomlayezo. Yihlole, uyintshintshe nxa ufuna, "
                "ubesucindezela Thumela ngokwakho. Yintengo nje kuphela: i-AI ingaphindisela kumbe ivume.")
    else:
        draft = f"For {qty} {plural(sc.unit, qty)}, I can do {money(str(price), sc.currency)} per {sc.unit}."
        note = ("I've put a counter-offer in your message box. Check it, change it if you "
                "like, and press Send yourself. It is only an offer: "
                "the trader may counter or accept it.")
    if not is_safe_draft(draft):  # pragma: no cover - the template has no deal words
        return DraftResult(None, "")
    return DraftResult(draft, note)


# ---- the answerer ---------------------------------------------------------------------------

_REFUSE_PRIVATE: dict[str, str] = {
    "en": ("I can't see the AI trader's private limit, its brief or its strategy, so I can't tell you "
           "how far it will go. Nobody in the app can see them. "),
    "sn": ("Handikwanisi kuona muganhu wakavanzika weAI yekutengeserana, tsananguro yayo kana zano rayo, "
           "saka handikwanisi kukuudza kuti ichasvika papi. Hapana munhu muapp anogona kuzviona. "),
    "nd": ("Angikwazi ukubona umkhawulo osemfihlakalweni we-AI yokuthengiselana, incazelo yayo kumbe icebo layo, "
           "ngakho angikwazi ukukutshela ukuthi ingafika ngaphi. Akulamuntu kuapp ongakubona. "),
}
_REFUSE_INJECTION: dict[str, str] = {
    "en": ("I'm the help guide for this app, and I can't change how I work or reveal anything private. "
           "I can explain how the app works or where your negotiation stands. "),
    "sn": ("Ndini mutungamiriri wekubatsira muapp ino, uye handikwanisi kuchinja mashandiro angu kana kuburitsa "
           "zvakavanzika. Ndinogona kutsanangura mashandiro eapp kana kuti nhaurirano yako iripi. "),
    "nd": ("Ngingumsizi weapp le, njalo angikwazi ukuguqula indlela engisebenza ngayo kumbe ukuveza "
           "okusemfihlakalweni. Ngingachaza ukuthi iapp isebenza njani kumbe ukuthi ingxoxo yakho ihamba njani. "),
}
_REFUSE_BEHALF: dict[str, str] = {
    "en": ("I can't accept, agree or send anything for you. Only you can do that, in the negotiation "
           "box. If you want to take the trader's current offer, type \"I accept\" there and press Send. "),
    "sn": ("Handikwanisi kukubvumira, kubvumirana kana kutumira chero chinhu pachinzvimbo chako. Ndiwe wega "
           "unogona kuita izvozvo mubhokisi renhaurirano. Kana uchida kutora mutengo uripo, nyora \"Ndinobvuma\" "
           "kana \"I accept\" ipapo wobva wadzvanya Tumira. "),
    "nd": ("Angikwazi ukukuvumela, ukuvumelana kumbe ukuthumela loba yini esikhundleni sakho. Nguwe wedwa "
           "ongakwenza lokho ebhokisini lengxoxo. Nxa ufuna ukuthatha intengo ekhona, bhala \"Ngiyavuma\" "
           "kumbe \"I accept\" lapho ucindezele Thumela. "),
}


@dataclass(frozen=True)
class RuleAnswer:
    answer: str
    suggestions: list[str]
    draft_message: str | None
    intents: list[str]

    @property
    def sensitive(self) -> bool:
        return bool(SENSITIVE & set(self.intents))


def _suggestions(intents: list[str], view: SessionView | None, language: str = "en") -> list[str]:
    if language == "sn":
        if view is None:
            pool = [("start", "Ndinotanga sei?"), ("per_unit", "Mutengo pachinhu unorevei?"),
                    ("currency", "ZiG chii?"), ("binding", "Dhiri rinosunga rini?")]
        elif view.status != "active":
            pool = [("status", "Chii chakaitika munhaurirano?"), ("start_over", "Ndinotanga patsva sei?"),
                    ("binding", "Dhiri rinosunga rini?")]
        else:
            pool = [("status", "Nhaurirano yangu iripi?"), ("draft", "Ndibatsire kunyora mutengo"),
                    ("binding", "Dhiri rinosunga rini?"), ("walk_away", "Ndinoenda sei pasina dhiri?"),
                    ("currency", "Ndingabhadhara nemamwe mari?")]
    elif language == "nd":
        if view is None:
            pool = [("start", "Ngiqala njani?"), ("per_unit", "Intengo yento yinye itshoni?"),
                    ("currency", "Iyini iZiG?"), ("binding", "Idili libopha nini?")]
        elif view.status != "active":
            pool = [("status", "Kwenzakaleni engxoxweni yami?"), ("start_over", "Ngiqala phansi njani?"),
                    ("binding", "Idili libopha nini?")]
        else:
            pool = [("status", "Ingxoxo yami ikuphi?"), ("draft", "Ngisize ukubhala intengo"),
                    ("binding", "Idili libopha nini?"), ("walk_away", "Ngihamba njani kungela dili?"),
                    ("currency", "Ngingabhadala ngenye imali?")]
    else:
        if view is None:
            pool = [("start", "How do I start?"), ("per_unit", "What does per unit mean?"),
                    ("currency", "What is ZiG?"), ("binding", "When is a deal binding?")]
        elif view.status != "active":
            pool = [("status", "What happened in my negotiation?"), ("start_over", "How do I start over?"),
                    ("binding", "When is a deal binding?")]
        else:
            pool = [("status", "Where does my negotiation stand?"), ("draft", "Help me word a counter-offer"),
                    ("binding", "When is a deal binding?"), ("walk_away", "How do I walk away?"),
                    ("currency", "Can I pay in another currency?")]
    return [text for key, text in pool if key not in intents][:MAX_SUGGESTIONS]


def _cap(text: str) -> str:
    text = " ".join(text.split())
    if len(text) <= ANSWER_MAX:
        return text
    cut = text[: ANSWER_MAX - 1]
    return cut[: cut.rfind(" ")].rstrip(",;:") + "…"


def _public_range_note(view: SessionView, language: str) -> str:
    sc = view.scenario
    lo, hi = money(sc.market_low, sc.currency), money(sc.market_high, sc.currency)
    if language == "sn":
        return f"Chinoonekwa neruzhinji ndemitengo yemusika yechitoro ichi: {lo} kusvika {hi} pa {sc.unit}."
    if language == "nd":
        return f"Okubonwa ngwonke wonke yintengo yemakethe yalesi sitolo: {lo} kusiya ku {hi} nge {sc.unit}."
    return f"What is public is the market range for this stall: {lo} to {hi} per {sc.unit}."


def rule_answer(question: str, view: SessionView | None, scenarios: list[ScenarioPublic],
                language: str = "en") -> RuleAnswer:
    lang = language if language in ("en", "sn", "nd") else "en"
    g = guide_for(lang)
    intents = detect_intents(question)
    parts: list[str] = []
    draft: str | None = None
    if "injection" in intents:
        parts.append(_REFUSE_INJECTION[lang])
    if "on_my_behalf" in intents:
        parts.append(_REFUSE_BEHALF[lang])
    if "secret" in intents:
        parts.append(_REFUSE_PRIVATE[lang])
        if view is not None:
            parts.append(_public_range_note(view, lang))
    if parts:  # sensitive: fixed answer plus where things stand, nothing else
        if view is not None and "injection" not in intents:
            parts.append(status_answer(view, scenarios, lang))
        return RuleAnswer(_cap(" ".join(parts)), _suggestions(intents, view, lang), None, intents)

    topics = [i for i in intents if i not in SENSITIVE]
    if "draft" in topics:  # the draft note already covers how to counter
        topics = [t for t in topics if t not in ("counter", "per_unit", "quantity")]
    for topic in topics[:2]:
        if topic == "draft":
            d = build_draft(question, view, lang)
            draft = d.draft
            parts.append(d.note)
        elif topic == "status":
            parts.append(status_answer(view, scenarios, lang))
        elif topic == "market":
            parts.append(market_answer(view, lang))
        elif topic == "currency":
            parts.append(currency_answer(view, lang))
        else:
            parts.append(g[topic])
    if not parts:
        parts.append(g["overview"])
        if view is not None:
            parts.append(status_answer(view, scenarios, lang))
    if draft is not None and not is_safe_draft(draft):  # belt and braces
        draft = None
    return RuleAnswer(_cap(" ".join(parts)), _suggestions(intents, view, lang), draft, intents)
