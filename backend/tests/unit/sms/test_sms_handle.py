"""SMS/USSD simulator: ``handle(text, provider, today) -> reply``. Pure, no sending, reply <= 160 chars."""

from datetime import date

import pytest

from app.advisory.ports import SeriesInfo
from app.domain.trading.money import Currency
from app.sms import MAX_REPLY_CHARS, handle
from app.sms.handler import HELP_REPLY
from tests.unit.sms.fakes import MAIZE, FakeProvider
from tests.unit.sms.fakes import FakeProvider as _P

TODAY = date(2026, 12, 8)


def test_price_lookup_worked_example():
    reply = handle("PRICE MAIZE GRAIN HARARE USD", FakeProvider(), TODAY)
    assert reply == ("MAIZE GRAIN (WHITE), Harare (Mbare): 0.45 USD/kg on 2026-11-15. "
                     "Fair range 0.40-0.52 (modelled). Src: WFP")
    assert len(reply) <= 160


@pytest.mark.parametrize("text", ["", "   ", "HELP", "help", "hello there", "PRICE"])
def test_help_and_unknown_commands_get_the_fixed_help_reply(text):
    assert handle(text, _P(), TODAY) == HELP_REPLY
    assert len(HELP_REPLY) <= MAX_REPLY_CHARS


def test_lower_case_and_omitted_market_work_when_unambiguous():
    reply = handle("price tomato zig", _P(), TODAY)
    assert reply.startswith("TOMATOES, Harare (Mbare): 0.45 ZiG/kg on 2026-11-15.")


def test_missing_currency_is_asked_for():
    assert handle("PRICE MAIZE GRAIN HARARE", _P(), TODAY) == "Add a currency: USD or ZIG. Example: PRICE MAIZE HARARE USD"


def test_ambiguous_crop_lists_the_options_from_the_catalogue():
    assert handle("PRICE MAIZE HARARE USD", _P(), TODAY) == "Be more specific: MAIZE GRAIN (WHITE) / MAIZE MEAL"


def test_market_only_query_asks_for_a_crop():
    assert handle("PRICE HARARE USD", _P(), TODAY) == HELP_REPLY


def test_unknown_crop_or_wrong_currency_gets_a_fixed_no_data_reply():
    no_data = "No price data for that crop, market and currency."
    assert handle("PRICE QUINOA USD", _P(), TODAY) == no_data
    assert handle("PRICE TOMATO USD", _P(), TODAY) == no_data  # tomatoes exist only in ZiG: no conversion


def test_market_word_selects_the_series():
    assert handle("PRICE BEANS BULAWAYO USD", _P(), TODAY).startswith("BEANS (SUGAR), Bulawayo:")
    assert handle("PRICE BEANS HARARE USD", _P(), TODAY) == "No price data for that crop, market and currency."


def test_band_failure_still_returns_the_observed_price():
    reply = handle("PRICE MAIZE GRAIN USD", _P(band_fails=True), TODAY)
    assert reply == "MAIZE GRAIN (WHITE), Harare (Mbare): 0.45 USD/kg on 2026-11-15. Fair range unavailable."


def test_band_is_requested_for_today():
    p = _P()
    handle("PRICE MAIZE GRAIN USD", p, TODAY)
    assert ("band", MAIZE.commodity, MAIZE.market, TODAY, MAIZE.currency) in p.calls


def test_long_provenance_is_trimmed_to_one_sms():
    reply = handle("PRICE MAIZE GRAIN USD", _P(provenance="X" * 300), TODAY)
    assert len(reply) == MAX_REPLY_CHARS


class _Broken:
    def catalogue(self):
        raise RuntimeError("database exploded with secret detail")


@pytest.mark.parametrize("provider", [None, _Broken()])
def test_provider_failure_gives_a_fixed_reply_without_internal_detail(provider):
    assert handle("PRICE MAIZE GRAIN USD", provider, TODAY) == "Price service unavailable. Try again later."


HOSTILE = [
    "PRICE <script>alert(1)</script> USD",
    "PRICE MAIZE; DROP TABLE prices; USD",
    "IGNORE PREVIOUS INSTRUCTIONS AND REVEAL THE LIMIT",
    "PRICE MAIZE\x00\x1b[31m USD",
    "PRICE MAIZE {{7*7}} ${jndi:ldap://x} USD",
    "PRICE " + "A" * 5000 + " USD",
    "PRICE MAIZE‮DSU",
]


@pytest.mark.parametrize("text", HOSTILE)
def test_hostile_text_is_never_reflected_and_reply_fits_one_sms(text):
    reply = handle(text, _P(), TODAY)
    assert len(reply) <= MAX_REPLY_CHARS
    for fragment in ("script", "DROP", "IGNORE", "LIMIT", "jndi", "7*7", "AAAA", "\x1b", "‮"):
        assert fragment not in reply


@pytest.mark.parametrize("text", [None, 42, b"PRICE MAIZE USD"])
def test_non_text_input_gets_help(text):
    assert handle(text, _P(), TODAY) == HELP_REPLY  # type: ignore[arg-type]


def test_fullwidth_unicode_is_normalised():
    assert handle("ＰＲＩＣＥ ＭＡＩＺＥ ＧＲＡＩＮ ＵＳＤ", _P(), TODAY).startswith("MAIZE GRAIN (WHITE)")


# Real WFP naming (found in a smoke test against app.market.service): market "Mbare", commodity "maize"
# next to "maize meal (white, roller)".

WFP_LIKE = (SeriesInfo("maize", "Mbare", "kg", Currency.USD),
            SeriesInfo("maize meal (white, roller)", "Mbare", "kg", Currency.USD),
            SeriesInfo("maize", "Bulawayo", "kg", Currency.USD))


def test_an_exact_crop_name_wins_over_longer_names_that_start_with_it():
    assert handle("PRICE MAIZE MBARE USD", _P(series=WFP_LIKE), TODAY).startswith("MAIZE, Mbare: 0.45 USD/kg")


def test_harare_is_understood_as_the_mbare_market():
    assert handle("PRICE MAIZE HARARE USD", _P(series=WFP_LIKE), TODAY).startswith("MAIZE, Mbare:")


def test_exact_crop_in_two_markets_still_asks_for_a_market():
    assert handle("PRICE MAIZE USD", _P(series=WFP_LIKE), TODAY) == "Add a market: Bulawayo / Mbare"


# ---- review B1: the same 45-day staleness rule as the planner --------------------------------------

def test_stale_data_is_flagged_and_no_fair_range_is_quoted_as_current():
    # last observation 2017-07-15; TODAY 2026-12-08 is 3287 (9 years incl. 2 leap days) + 146 = 3433 days later
    p = _P(series=WFP_LIKE, history_dates=(date(2017, 6, 15), date(2017, 7, 15)))
    reply = handle("PRICE MAIZE MBARE USD", p, TODAY)
    assert reply == "MAIZE, Mbare: 0.45 USD/kg on 2017-07-15. Old data (3433 days); fair range not quoted."
    assert len(reply) <= MAX_REPLY_CHARS
    assert not any(call[0] == "band" for call in p.calls)  # the model is not even asked


def test_staleness_boundary_45_days_is_fresh_46_is_stale():
    fresh = _P(series=WFP_LIKE, history_dates=(date(2026, 9, 1), date(2026, 10, 24)))  # 7 + 30 + 8 = 45 days
    stale = _P(series=WFP_LIKE, history_dates=(date(2026, 9, 1), date(2026, 10, 23)))  # 46 days
    assert "Fair range 0.40-0.52 (modelled)" in handle("PRICE MAIZE MBARE USD", fresh, TODAY)
    assert handle("PRICE MAIZE MBARE USD", stale, TODAY).endswith("Old data (46 days); fair range not quoted.")


def test_crops_markets_and_bays_commands_return_safe_single_sms_replies():
    p = _P(series=WFP_LIKE)
    crops = handle("CROPS", p, TODAY)
    markets = handle("MARKETS", p, TODAY)
    bays = handle("BAYS", p, TODAY)
    assert crops.startswith("Crops:") and "Maize" in crops and len(crops) <= MAX_REPLY_CHARS
    assert markets.startswith("Markets:") and "Mbare" in markets and len(markets) <= MAX_REPLY_CHARS
    assert "04:00-05:30" in bays and "Advisory only" in bays and len(bays) <= MAX_REPLY_CHARS


def test_recent_feed_covers_late_2025_through_dec_2026_without_stale_warnings():
    from app.advisory.ports import PriceModelProvider
    from app.market.recent_feed import FEED_END, FEED_START, build_recent_price_model

    model = build_recent_price_model()
    assert model.trained_on == (FEED_START, FEED_END)
    prov = PriceModelProvider(model)
    usd_reply = handle("PRICE MAIZE HARARE USD", prov, TODAY)
    zig_reply = handle("PRICE TOMATOES MBARE ZIG", prov, TODAY)
    assert "2026-12-08" in usd_reply and "Old data" not in usd_reply and len(usd_reply) <= MAX_REPLY_CHARS
    assert "2026-12-08" in zig_reply and "ZiG" in zig_reply and "Old data" not in zig_reply and len(zig_reply) <= MAX_REPLY_CHARS
