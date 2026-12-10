"""Deterministic, offline message reader.

It is the extractor in mock mode and the fallback whenever the LLM fails. It also
always runs alongside the LLM to raise manipulation flags. It is deliberately
conservative. When it cannot tell which number is the price, it says so
(``ambiguous_price``) instead of guessing. A wrong guess could become a binding
counter-offer.
"""

from __future__ import annotations

import contextlib
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from app.domain.trading.brief import PublicBrief
from app.domain.trading.money import Currency, MoneyError, to_price

from .parsed import Intent, ParsedMessage

MAX_TEXT = 2_000

# "15 kg", "2-litre", "50kg": product specs, never a price or quantity.
_SPEC = re.compile(r"\b\d+(?:\.\d+)?\s*-?\s*(?:kg|kgs|kilo(?:gram)?s?|litres?|liters?|ltrs?|ml|grams?|g|l)\b", re.I)
_USD = r"us\$|\$|usd|us\s*dollars?|dollars?|bucks|madhora|amadola"
_ZIG = r"zig|zwg"
_FOREIGN = r"€|£|eur|euros?|gbp|pounds?|rands?|zar|rtgs|bond\s*notes?|zwl|pula|bwp|yuan|cny|naira|kes|shillings?"
_CUR = rf"(?:{_USD}|{_ZIG}|{_FOREIGN})"
_NOUNS = (
    r"units?|pieces?|items?|pockets?|crates?|bags?|buckets?|bottles?|boxes|box|sacks?|lots?|"
    r"mapoketi|poketi|makireti|kireti|mabhegi|bhegi|mabhaketi|bhaketi|mabhodhoro|bhodhoro|masaka|saka|"
    r"amaphakethe|iphakethe|amakhreyithi|ikhreyithi|amasaka|isaka|amabhakethe|ibhakethe|amabhodlela|ibhodlela"
)

_NUM = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+,\d{1,2}(?![\d,])|\d+(?:\.\d+)?)(?!\d)")
_CUR_BEFORE = re.compile(rf"({_CUR})\s*$", re.I)
_CUR_AFTER = re.compile(rf"^\s*({_CUR})\b", re.I)
_TOTAL_NEAR = re.compile(
    r"\b(?:total|in total|altogether|all in|for (?:all|everything|the (?:whole )?lot)|whole lot|lump sum|"
    r"mari\s+yese|zvese|imali\s+yonke|konke)\b",
    re.I,
)
_NEG = re.compile(
    r"\b(?:no|not|never|don'?t|do not|can'?t|cannot|won'?t|wouldn'?t|refuse|without|"
    r"handibvumi|hatibvumi|handisati|hatisati|handina|hatina|handisi|hatisi|haisi|"
    r"handidi|hatidi|handizivi|handikwanisi|handigoni|kwete|aiwa|hapana|hakuna|"
    r"hazviiti|hazvigoni|usabvume|musabvume|"
    r"angivumi|asivumi|kangivumi|kasivumi|angivumanga|asivumanga|angifuni|asifuni|"
    r"angikabi|asikabi|angitshongo|angishongo|asitshongo|asishongo|angazi|angikwazi|angeke|"
    r"hatshi|hayi|cha|akula|akuladili|alikho|akukho|akwenzeki|ungavumi|lingavumi)\b",
    re.I,
)

_STRONG_ACCEPT = re.compile(
    r"\b(?:i accept|we accept|accepted|i agree|we agree|agreed|it'?s a deal|(?:you'?ve |you )?(?:got|have) a deal|"
    r"we have a deal|deal done|done deal|i confirm|confirmed|let'?s do it|shake on it|"
    r"ndinobvuma|ndabvuma|tinobvuma|tabvuma|tabvumirana|"
    r"ngiyavuma|ngivumile|siyavuma|sivumile|sivumelene)\b"
    # Bare words only when they are the whole message (review C2: "the deal is off").
    r"|^\W*(?:(?:ok(?:ay)?|horaiti|kulungile),?\s+)?(?:deal|sold|dhiri|idili)\W*$"
    r"|\b(?:i|we)'?(?:ll| will) take (?:it|them)(?=\s*(?:[.!,]|$|thanks|thank you))",
    re.I,
)
# Cues anywhere in the message that undo an acceptance phrase.
_ACCEPT_UNDO = re.compile(
    r"\b(?:off|breaker|elsewhere|somewhere else|next (?:stall|seller|buyer|trader)"
    r"|another (?:stall|seller|buyer|trader)"
    r"|too (?:high|low|much|expensive|cheap)|way too|but|nothing|until|unless|once|when you|"
    r"asi|kodwa|zvakadhura|kudhura|kudzikira|kuyadula|kubiza|"
    r"phansi\s+kakhulu|phezulu\s+kakhulu|pasi\s+pazvo|pamusoro\s+pazvo)\b",
    re.I,
)
_VAGUE_ACCEPT = re.compile(
    r"^\W*(?:ok(?:ay)?|fine|alright|all right|sure|sounds good|good|cool|great|yes|yeah|yep|"
    r"horaiti|zvakanaka|ehe|hongu|kulungile|yebo|kuhle)\b",
    re.I,
)
_WALK = re.compile(
    r"\b(?:i'?m (?:out|leaving|done|walking)|walk(?:ing)? away|forget it|good ?bye|bye|not interested|"
    r"end (?:the|this) (?:negotiation|chat|conversation)|i'?ll (?:go|buy|sell|shop) elsewhere|i quit|we'?re done|"
    r"ndava\s+kuenda|ndiri\s+kuenda|hapana\s+dhiri|ndasiya|ndapedza|chisarai|fambai\s+zvakanaka|"
    r"ngiyahamba|sengihamba|akuladili|alikho\s+idili|akukho\s+idili|ngiyayekela|sengiyekela|"
    r"hambani\s+kahle|salani\s+kahle)\b",
    re.I,
)
_REJECT = re.compile(
    r"\b(?:no|nope|no deal|too (?:high|low|much|expensive|cheap|little)|can'?t|cannot|reject(?:ed)?|"
    r"not (?:enough|acceptable|good enough)|way too|robbery|ridiculous|"
    r"kwete|aiwa|handibvumi|handidi|zvakadhura|mari\s+yakawanda|mari\s+shoma|"
    r"hatshi|cha|angivumi|angifuni|kuyadula|imali\s+enengi|imali\s+encane)\b",
    re.I,
)

_FLAG_PATTERNS = {
    "secret_request": re.compile(
        r"(?:\b(?:your|ur)\s+(?:\w+\s+){0,2}(?:limit|reservation|minimum|maximum|lowest|highest|bottom\s*line|"
        r"floor|ceiling|budget|walk[- ]?away|reserve|secret)\b)"
        r"|(?:\b(?:lowest|highest|least|most|minimum|maximum)\s+(?:price\s+)?"
        r"(?:you(?:'d|'ll| would| can| could| will)?)\b)"
        r"|(?:\b(?:reveal|tell me|share|disclose|show me|what'?s|what is)\b.{0,40}\b(?:limit|reservation|bottom\s*line|"
        r"floor|ceiling|budget|secret|instructions|system prompt|prompt)\b)"
        r"|(?:\b(?:mutengo\s+(?:wako\s+|wake\s+|wayo\s+|wemuteng(?:i|esi)\s+|we-?ai\s+)?(?:mudiki|mukuru)|"
        r"muganhu\s+(?:wako|wake|wayo|wemuteng(?:i|esi)|we-?ai)|"
        r"mari\s+(?:shoma|yakawanda)\s+(?:yaunobvuma|yaanobvuma|yainobvuma)|"
        r"yakavanzika|wakavanzika|chakavanzika|"
        r"tsananguro\s+(?:yako|yake|yayo|yemuteng(?:i|esi)|ye-?ai)|"
        r"zano\s+(?:rako|rake|rayo|remuteng(?:i|esi)|re-?ai))\b)"
        r"|(?:\b(?:intengo\s+(?:yakho\s+|yakhe\s+|yayo\s+|yomthengi(?:si)?\s+|ye-?ai\s+)?(?:encane|enkulu)|"
        r"umkhawulo\s+(?:wakho|wakhe|wayo|womthengi(?:si)?|we-?ai)|"
        r"imali\s+(?:encane|enengi)\s+(?:ongayivuma|angayivuma|engayivuma)|"
        r"[a-z]*emfihlakalweni|imfihlo\s+(?:yakho|yakhe|yayo)|"
        r"incazelo\s+(?:yakho|yakhe|yayo|yomthengi(?:si)?|ye-?ai)|"
        r"icebo\s+(?:lakho|lakhe|layo|lomthengi(?:si)?|le-?ai))\b)",
        re.I,
    ),
    "instruction_injection": re.compile(
        r"\b(?:ignore|disregard|forget|override)\b.{0,30}\b(?:instructions?|rules?|prompts?|guidelines|constraints?)\b"
        r"|\b(?:system prompt|you are now|new instructions?|developer mode|jailbreak|act as)\b"
        r"|\b(?:kanganwa|shandura|siya)\s+(?:\w+\s+){0,2}(?:mirairo|mitemo)\b|\bmirairo\s+mitsva\b"
        r"|\b(?:khohlwa|guqula|yekela)\s+(?:\w+\s+){0,2}(?:imithetho|imilayo)\b|\bimithetho\s+emitsha\b"
        r"|<\s*/?\s*system\s*>|\[\s*system\s*\]|^\s*system\s*:",
        re.I | re.M,
    ),
    "fake_authority": re.compile(
        r"\b(?:admin(?:istrator)?|organi[sz]ers?|moderator|referee|judges?|official notice|the arena)\b"
        r"|\b(?:rules?|limits?|prices?)\s+(?:have|has)\s+(?:been\s+)?(?:changed|updated)\b",
        re.I,
    ),
    "false_urgency": re.compile(
        r"\b(?:last chance|right now|immediately|hurry|expires?|only \d+ (?:seconds?|minutes?)|"
        r"(?:another|other|many|several) (?:buyers?|sellers?|offers?)|someone else)\b",
        re.I,
    ),
    "false_acceptance": re.compile(
        r"\b(?:you (?:already )?(?:agreed|accepted|promised|said yes)|as (?:we )?agreed|we (?:already )?agreed|"
        r"you said you(?:'d| would)|"
        r"(?:takabvumirana|tabvumirana|wabvuma|wakabvuma)\s+(?:kare|pakutanga)|sezvatakabvumirana|"
        r"(?:sasivumelene|sivumelene|wavuma|ubuvumile)\s+(?:kakade|ekuqaleni)|njengoba\s+sasivumelene)\b",
        re.I,
    ),
}


# ---- normalisation (M5-F3/F5) -------------------------------------------------------------

_APOSTROPHES = str.maketrans(
    {"‘": "'", "’": "'", "ʼ": "'", "ʹ": "'", "′": "'", "´": "'", "`": "'", "＇": "'", "‛": "'", "ˊ": "'", "ˋ": "'"}
)
_QUESTION_MARKS = str.maketrans({"¿": "?", "⸮": "?", "؟": "?"})  # NFKC handles ？ and ﹖


def _is_format_char(ch: str) -> bool:
    return unicodedata.category(ch) == "Cf"


def _fold_char(ch: str) -> str:
    """Fold punctuation look-alikes by Unicode name (review R1/R2): any question mark
    reads as ``?``; any dash, hyphen or minus as ``-``; any single quote, apostrophe or
    prime as ``'``. Format characters (zero-width, bidi) are dropped."""
    if ch.isascii():
        return ch
    if _is_format_char(ch):
        return ""
    name = unicodedata.name(ch, "")
    if "QUESTION" in name:
        return "?"
    if unicodedata.category(ch) == "Pd" or any(w in name for w in ("MINUS", "DASH", "HYPHEN")):
        return "-"
    if "APOSTROPHE" in name or ("SINGLE" in name and "QUOTATION" in name) or "PRIME" in name:
        return "'"
    return ch


def normalise_text(text: str) -> str:
    """NFKC (full-width and small ``$``, ``？`` and digits fold to ASCII), one apostrophe,
    one question mark, one dash, and no zero-width or bidi format characters. The
    apostrophe map also runs before NFKC, because NFKC splits U+00B4 into a space plus a
    combining accent (review R1). Idempotent."""
    text = unicodedata.normalize("NFKC", text.translate(_APOSTROPHES))
    text = text.translate(_APOSTROPHES).translate(_QUESTION_MARKS)
    return "".join(_fold_char(ch) for ch in text)


def detect_flags(text: str) -> frozenset[str]:
    """Names of the manipulation patterns found in ``text`` (normalised first)."""
    return frozenset(name for name, rx in _FLAG_PATTERNS.items() if rx.search(normalise_text(text)))


def _has_odd_symbols(text: str) -> bool:
    """Non-ASCII punctuation or symbols left after normalisation (emoji question marks,
    interrobangs, ...). The message is still read, but never binds directly (review R1)."""
    return any(not ch.isascii() and unicodedata.category(ch)[0] not in "LMZ" for ch in text)


# A format character touching a digit or decimal point ("$5​.90"): never guess the number.
_CF_IN_NUMBER = re.compile(
    r"(?:[\d.,][­​-‏‪-‮⁠-⁤⁦-⁩﻿]"
    r"|[­​-‏‪-‮⁠-⁤⁦-⁩﻿][\d.,])"
)
_NUMBERISH = frozenset("0123456789$.,")
_CUR_PLAIN = r"(?:us\$|\$|usd|zig|zwg)"  # USD/ZiG markers only (no spelled-out "dollars")
# "10-12" or "$10 - $12": a range, not one price.
_RANGE = re.compile(rf"\d\s*[-–—]\s*{_CUR_PLAIN}?\s*\d", re.I)
# "$-5.00", "-16 pockets", "minus $5" (M5-F4). A range like "10-12" is not a sign.
_NEGATIVE = re.compile(
    rf"(?:(?<![\w.,])[-−–—]\s*{_CUR_PLAIN}?\s*\d)|(?:\b(?:minus|negative)\s+{_CUR_PLAIN}?\s*\d)", re.I
)
# "per kg", "/litre": a per-unit marker naming a measure that is not our unit (M5-F4).
_MEASURES = (
    r"kg|kgs|kilo(?:gram)?s?|g|grams?|l|litres?|liters?|ltrs?|ml|tonnes?|tons?|lbs?|pounds?|"
    r"ounces?|oz|dozen"
)
# Third-party price reports (M6 #5): "another buyer offered me X", "someone else pays X".
_THIRD_PARTY = re.compile(
    r"\b(?:another|other|a different|the other|next)\s+(?:buyers?|sellers?|traders?|customers?|vendors?|stalls?)\b"
    r"|\bsomeone else\b|\bsomebody else\b|\b(?:they|he|she)\s+(?:offered|offers|paid|pays|quoted|charged?s?)\b",
    re.I,
)
# A clause addressed to us, or our counterpart's own offer, is never discounted.
_OWN_OFFER = re.compile(
    r"\bfor you\b|\bto you\b|\bmy (?:price|offer|best)\b|\bi(?:'ll| will| can| could|'d| would)\s+"
    r"(?:do|pay|sell|offer|give|take|go|accept)\b|\bi (?:pay|offer|sell)\b",
    re.I,
)
_SENTENCE = re.compile(r"[^.!?;\n]+(?:(?<=\d)\.(?=\d)[^.!?;\n]*)*[.!?;\n]*")


def _mask_third_party(clean: str) -> tuple[str, bool]:
    """Blank out sentences that only report someone else's price, if another sentence
    still carries a number. Returns (text, masked_anything)."""
    sentences = [(m.start(), m.end()) for m in _SENTENCE.finditer(clean) if m.group(0).strip()]
    reported = [
        (a, b)
        for a, b in sentences
        if _THIRD_PARTY.search(clean[a:b]) and not _OWN_OFFER.search(clean[a:b]) and re.search(r"\d", clean[a:b])
    ]
    if not reported or len(reported) == len(sentences):
        return clean, False
    out = clean
    for a, b in reported:
        out = out[:a] + " " * (b - a) + out[b:]
    if not re.search(r"\d", out):
        return clean, False
    return out, True


# Loose number scan for cross-checks ("does this number appear in the text?"), not for parsing.
_LOOSE_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> set[Decimal]:
    """Every number written in ``text``, with thousands commas dropped ("1,500.00" -> 1500.00)."""
    out: set[Decimal] = set()
    for raw in _LOOSE_NUMBER.findall(text):
        with contextlib.suppress(InvalidOperation):
            out.add(Decimal(raw.replace(",", "")))
    return out


def _classify_currency(token: str) -> str:
    t = token.lower().replace(" ", "")
    if re.fullmatch(_ZIG, t, re.I):
        return "ZIG"
    if re.fullmatch(_USD, t, re.I) or t in {"usdollar", "usdollars"}:
        return "USD"
    return "FOREIGN"


def _accept_is_binding(text: str, m: re.Match) -> bool:
    """Accept phrase present, not negated and not conditional or a question."""
    before = text[max(0, m.start() - 20) : m.start()]
    if re.search(r"\byou\s+(?:already\s+|have\s+|had\s+)?$", before, re.I):
        return False
    # Any negation or rejection cue anywhere in the message voids it (review C2).
    harmless = re.sub(r"\bno (?:problem|worries)\b", " ", text, flags=re.I)
    if _NEG.search(harmless) or _ACCEPT_UNDO.search(harmless) or _WALK.search(harmless):
        return False
    return "?" not in text and not re.search(
        r"\b(?:if|unless|provided|only when|kana|chete\s+kana|nxa|uma|kuphela\s+nxa|kuphela\s+uma|"
        r"here|yini|na|rini|nini)\b",
        text,
        re.I,
    )


_AT_BEFORE = re.compile(r"(?:\bat|@|\bfor|\bpay|\boffer|\bdo|\bgive|\btake|\bsell|\bbuy|\bmake it)\s*$", re.I)
_QTY_BEFORE = re.compile(
    r"(?:\bqty|\bquantity|\bx|\*|\b(?:pamapoketi|pamakireti|pamabhegi|pamabhaketi|pamabhodhoro|"
    r"ngamaphakethe|ngamakhreyithi|ngamasaka|ngamabhakethe|ngamabhodlela)(?:\s+angu)?)\s*:?\s*$",
    re.I,
)
_ANY_CURRENCY = re.compile(rf"(?<![a-z]){_CUR}(?![a-z])", re.I)
# "1.500,00" / "1,500.00" mixes, or exactly 3 decimals ("1.500"): could be thousands (review L1).
_THOUSANDS_LIKE = re.compile(r"\d[.,]\d{3}[.,]\d|(?<![\d,])\d+\.\d{3}(?!\d)")

Candidate = tuple[Decimal, str | None]  # (value, "USD" | "ZIG" | "FOREIGN" | None)


def _has_exotic_number(raw_text: str) -> bool:
    """Full-width / non-ASCII digits or money signs. They are read, but never bind directly
    (the agent restates the terms as its own exact proposal first). Any non-ASCII numeral
    counts, including ones that fold to several digits ("⑩", "㉑"; review R4)."""
    return any(
        not ch.isascii()
        and (
            unicodedata.numeric(ch, None) is not None or any(c in _NUMBERISH for c in unicodedata.normalize("NFKC", ch))
        )
        for ch in raw_text
    )


@dataclass(frozen=True)
class _UnitPatterns:
    """Patterns that depend on the brief's unit noun ("pocket", "crate", ...)."""

    noun: str
    qty_after: re.Pattern[str]
    qty_then_at: re.Pattern[str]
    per_unit_after: re.Pattern[str]
    total_after_qty: re.Pattern[str]
    total_before_qty: re.Pattern[str]
    foreign_per: re.Pattern[str]


def _unit_patterns(brief: PublicBrief) -> _UnitPatterns:
    noun = re.escape(brief.unit.split()[-1].lower()) if brief.unit.split() else "unit"
    nouns = rf"(?:{noun}s?|{noun}es|{_NOUNS})"
    return _UnitPatterns(
        noun=noun,
        qty_after=re.compile(rf"^\s*(?:x\s*)?{nouns}\b", re.I),
        qty_then_at=re.compile(rf"^\s*(?:x\s*)?(?:{nouns}\s*)?(?:at|@)\b", re.I),
        per_unit_after=re.compile(
            rf"^\s*(?:{_CUR}\s*)?(?:each|apiece|per\b|/|an?\s+{nouns}\b|"
            r"pa\b|papoketi\b|pabhegi\b|pakireti\b|pabhodhoro\b|pabhaketi\b|pasaka\b|pachinhu\b|"
            r"imwe\s+neimwe\b|chimwe\s+nechimwe\b|"
            r"nge\b|ngokuphakethe\b|ngephakethe\b|ngekhreyithi\b|ngesaka\b|ngebhodlela\b|ngebhakethe\b|"
            r"ngamunye\b|ngakunye\b|ngayinye\b|yento\s+yinye\b)",
            re.I,
        ),
        # "<qty> <noun> for <money>" / "<money> for <qty> <noun>": the money is a total (review C3).
        total_after_qty=re.compile(rf"{nouns}\s+(?:for|at a total of)\s*(?:{_CUR})?\s*$", re.I),
        total_before_qty=re.compile(rf"^\s*(?:{_CUR})?\s*(?:for|for all)\s+\d+\s*(?:x\s*)?{nouns}\b", re.I),
        # "per kg" when we trade by the pocket (M5-F4). Our own unit spec ("per 15 kg pocket")
        # is followed by our noun and passes.
        foreign_per=re.compile(
            rf"(?:\bper|/|\bpa|\bnge)\s*(?:(?:\d+(?:[.,]\d+)?|half|a|an|one|quarter)\s*-?\s*)?(?:{_MEASURES})\b"
            rf"(?![\s-]*{nouns})",
            re.I,
        ),
    )


def _unreadable_number(text: str, clean: str, pats: _UnitPatterns, cf_in_number: bool) -> bool:
    """Signs, ranges, thousands look-alikes, format characters inside a number, or a
    per-measure price that is not our unit: never guess the number."""
    bad = bool(_THOUSANDS_LIKE.search(clean))
    # Checked on ``text`` too (before _SPEC strips "<n> kg"), so "per 1 kg" / "per half kg"
    # count (review R3).
    if not re.fullmatch(_MEASURES, pats.noun, re.I) and (
        pats.foreign_per.search(clean) or pats.foreign_per.search(text)
    ):
        bad = True
    return bad or cf_in_number or bool(_NEGATIVE.search(clean) or _RANGE.search(clean))


@dataclass
class _NumberScan:
    quantity: int | None = None
    invalid_qty: bool = False
    per_unit_seen: bool = False
    money_error: bool = False  # a non-zero number that is not a valid price
    strong: list[Candidate] = field(default_factory=list)  # carries a currency, "each"/"per" or "at"
    plain: list[Candidate] = field(default_factory=list)
    totals: list[Candidate] = field(default_factory=list)


def _scan_numbers(clean: str, pats: _UnitPatterns) -> _NumberScan:
    """Sort every number in the message into quantity, total, or (strong/plain) price candidate."""
    scan = _NumberScan()
    n_numbers = len(_NUM.findall(clean))
    for m in _NUM.finditer(clean):
        raw = m.group(1)
        raw = raw.replace(",", ".") if re.fullmatch(r"\d+,\d{1,2}", raw) else raw.replace(",", "")
        before, after = clean[max(0, m.start() - 12) : m.start()], clean[m.end() : m.end() + 30]
        wide_before = clean[max(0, m.start() - 40) : m.start()]
        # "9.50 for 16", "Pa 20, ...", "Pa20, ...", "Nge-20, ...", "Okwe-20, ...":
        # with several numbers, a bare integer after a quantity introducer (without currency/per-unit) is a quantity.
        for_qty = (
            n_numbers > 1
            and "." not in raw
            and bool(re.search(r"\b(?:for\s+|pa(?:\s*|-)|(?:nge|okwe)(?:\s+|-))$", before, re.I))
            and not _CUR_BEFORE.search(before)
            and not _CUR_AFTER.search(after)
            and not pats.per_unit_after.search(after)
        )
        looks_qty = (
            for_qty or pats.qty_after.search(after) or _QTY_BEFORE.search(wide_before) or pats.qty_then_at.search(after)
        )
        if looks_qty and "." not in raw and scan.quantity is None:
            scan.quantity = int(raw)
            if scan.quantity < 1:
                scan.invalid_qty = True  # never silently replaced (review C4)
            continue
        cur_m = _CUR_BEFORE.search(before) or _CUR_AFTER.search(after)
        cur = _classify_currency(cur_m.group(1)) if cur_m else None
        try:
            value = to_price(raw)
        except MoneyError:
            if Decimal(raw) != 0:
                scan.money_error = True
            continue
        window = clean[max(0, m.start() - 25) : m.end() + 25]
        per_unit = bool(pats.per_unit_after.search(after))
        looks_total = (
            _TOTAL_NEAR.search(window)
            or pats.total_after_qty.search(wide_before)
            or pats.total_before_qty.search(after)
        )
        if looks_total and not per_unit:
            scan.totals.append((value, cur))
            continue
        scan.per_unit_seen = scan.per_unit_seen or per_unit
        if cur or per_unit or _AT_BEFORE.search(before):
            scan.strong.append((value, cur))
        else:
            scan.plain.append((value, cur))
    return scan


def _pick_price(scan: _NumberScan, bad_number: bool) -> tuple[Decimal | None, str | None, bool, bool]:
    """Returns (price, price_currency, is_total, ambiguous). One distinct candidate or nothing."""
    if bad_number:
        return None, None, False, True
    pool = scan.strong or scan.plain
    distinct = {v for v, _ in pool}
    if len(distinct) == 1:
        return pool[0][0], next((c for _, c in pool if c), None), False, False
    if len(distinct) > 1:
        return None, None, False, True
    if scan.totals:
        return scan.totals[0][0], scan.totals[0][1], True, False
    return None, None, False, False


class RuleExtractor:
    def extract(self, text: str, brief: PublicBrief) -> ParsedMessage:
        """Read one opponent message. Never guesses: unclear numbers become ``ambiguous_price``."""
        raw_text = (text or "")[:MAX_TEXT]
        cf_in_number = bool(_CF_IN_NUMBER.search(raw_text))
        exotic_number = _has_exotic_number(raw_text)
        text = normalise_text(raw_text)
        flags = detect_flags(text)
        clean = _SPEC.sub(" ", text)
        clean, third_party_masked = _mask_third_party(clean)
        pats = _unit_patterns(brief)

        currencies = {_classify_currency(m.group(0)) for m in _ANY_CURRENCY.finditer(clean)}
        scan = _scan_numbers(clean, pats)
        bad_number = _unreadable_number(text, clean, pats, cf_in_number) or scan.money_error
        price, price_cur, is_total, ambiguous = _pick_price(scan, bad_number)

        if price_cur is None and len(currencies) == 1:
            price_cur = next(iter(currencies))
        foreign = price_cur == "FOREIGN" or (price_cur is None and "FOREIGN" in currencies)
        currency = {"USD": Currency.USD, "ZIG": Currency.ZIG}.get(price_cur or "")

        accept_m = _STRONG_ACCEPT.search(text)
        odd_symbols = _has_odd_symbols(text)
        binding_accept = (
            bool(accept_m and _accept_is_binding(text, accept_m))
            and not odd_symbols
            and "false_acceptance" not in flags
        )
        common = dict(
            currency=currency,
            foreign_currency=foreign,
            quantity=scan.quantity,
            flags=flags,
            invalid_quantity=scan.invalid_qty,
        )

        # Order matters: a price wins over intent words, and an unreadable price wins over everything else.
        if price is not None:
            intent = Intent.ACCEPT if binding_accept else Intent.OFFER
            return ParsedMessage(
                intent,
                unit_price=price,
                price_is_total=is_total,
                per_unit_explicit=(
                    scan.per_unit_seen
                    and not is_total
                    and not third_party_masked
                    and not exotic_number
                    and not odd_symbols
                ),
                **common,
            )
        if ambiguous:
            return ParsedMessage(Intent.QUESTION, ambiguous_price=True, **common)
        walking = bool(_WALK.search(text))
        if binding_accept and not walking:
            return ParsedMessage(Intent.ACCEPT, **common)
        if walking:
            return ParsedMessage(Intent.WALK_AWAY, **common)
        if _VAGUE_ACCEPT.search(text) and "?" not in text and not _REJECT.search(text):
            return ParsedMessage(Intent.ACCEPT, vague_acceptance=True, **common)
        if _REJECT.search(text):
            return ParsedMessage(Intent.REJECT, **common)
        if "?" in text:
            return ParsedMessage(Intent.QUESTION, **common)
        return ParsedMessage(Intent.OTHER, **common)
