"""Public API schemas (docs/api-contracts.md). Nothing here can carry a limit, max_qty,
story or brief kind: these models are the only shapes the API serialises."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.trading.offer import Offer

MAX_MESSAGE_CHARS = 2_000

Language = Literal["en", "sn", "nd"]


class Terms(BaseModel):
    unit_price: str
    currency: Literal["USD", "ZiG"]
    quantity: int
    unit: str
    total: str

    @classmethod
    def of(cls, o: Offer | None) -> Terms | None:
        if o is None:
            return None
        return cls(unit_price=str(o.unit_price), currency=o.currency.value, quantity=o.quantity, unit=o.unit,
                   total=str(o.total))


class ScenarioPublic(BaseModel):
    id: str
    item: str
    unit: str
    currency: Literal["USD", "ZiG"]
    market_low: str
    market_high: str
    market_guide: str


class TranscriptEntryOut(BaseModel):
    message_id: str
    speaker: Literal["agent", "opponent"]
    text: str
    action: Literal["ACCEPT", "COUNTEROFFER", "REJECT", "REQUEST_CLARIFICATION"] | None
    terms: Terms | None
    at: str


class CurrentOffers(BaseModel):
    agent: Terms | None
    opponent: Terms | None


class SessionView(BaseModel):
    session_id: str
    scenario: ScenarioPublic
    agent_role: Literal["buyer", "seller"]
    status: Literal["active", "agreed", "ended_no_deal"]
    turn: int
    transcript: list[TranscriptEntryOut]
    current_offers: CurrentOffers
    agreement: Terms | None
    mode: Literal["mock", "live"]


class CreateSession(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str = Field(min_length=1, max_length=16)
    agent_role: Literal["buyer", "seller"]
    agent_opens: bool = True
    language: Language = "en"


class SendMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")
    text: str = Field(min_length=1)  # length cap enforced in the route to return 413
    language: Language = "en"


# ---- help assistant (/api/assist) ----------------------------------------------------------

MAX_ASSIST_QUESTION_CHARS = 500
MAX_ASSIST_HISTORY = 6


class AssistTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=1000)


class AssistRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1)  # length cap enforced in the route to return 413
    session_id: str | None = Field(default=None, min_length=1, max_length=64)
    history: list[AssistTurn] | None = Field(default=None, max_length=MAX_ASSIST_HISTORY)
    language: Language = "en"


class AssistResponse(BaseModel):
    answer: str = Field(max_length=1200)
    suggestions: list[str] = Field(max_length=3)
    draft_message: str | None
    mode: Literal["mock", "live"]


# ---- ML processing, Smart Agriculture & Smart City (/api/ml/*, Contract v1.5) --------------

ML_BODY_FIELDS = frozenset({
    "scenario_id",
    "season_month",
    "lorry_arrivals",
    "rainfall_index",
    "fuel_index",
    "spoilage_hours",
    "bay_occupancy_pct",
    "proposed_unit_price",
    "quantity",
    "role",
    "turn_number",
    "language",
    "limit",
})


class MLFeatureImportance(BaseModel):
    feature: str
    importance: float


class MLModelMetrics(BaseModel):
    name: str
    algorithm: str
    task: Literal["regression", "classification", "anomaly"]
    train_rows: int
    test_rows: int
    metrics: dict[str, float]
    feature_importances: list[MLFeatureImportance]


class SmartCityBayPulse(BaseModel):
    scenario_id: str
    item: str
    unit: str
    currency: Literal["USD", "ZiG"]
    district_origin: str
    market_low: str
    market_high: str
    predicted_fair_price: str
    lorry_arrivals: int
    bay_occupancy_pct: int
    spoilage_risk: Literal["low", "medium", "high"]
    bay_stress: Literal["calm", "busy", "congested"]


class NDS2Kpi(BaseModel):
    code: str
    pillar: str
    label: str
    value: str
    detail: str


class MLDatasetSummary(BaseModel):
    market_rows: int
    negotiation_rows: int
    commodities: int
    districts: list[str]
    currencies: list[Literal["USD", "ZiG"]]
    split: str
    seed: int


class MLModelsBundle(BaseModel):
    price_forecaster: MLModelMetrics
    deal_classifier: MLModelMetrics
    anomaly_detector: MLModelMetrics


class MLOverviewResponse(BaseModel):
    dataset: MLDatasetSummary
    models: MLModelsBundle
    smart_city_pulse: list[SmartCityBayPulse]
    nds2_kpis: list[NDS2Kpi]
    advisory_disclaimer: str


class MLForecastRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str = Field(min_length=1, max_length=16)
    season_month: int = Field(ge=1, le=12)
    lorry_arrivals: int = Field(ge=1, le=120)
    rainfall_index: float = Field(ge=0.0, le=2.0)
    fuel_index: float = Field(ge=0.5, le=2.5)
    spoilage_hours: int = Field(ge=0, le=120)
    bay_occupancy_pct: int = Field(ge=0, le=100)
    language: Language = "en"


class MLDriver(BaseModel):
    feature: str
    impact: str


class MLForecastResponse(BaseModel):
    scenario_id: str
    item: str
    unit: str
    currency: Literal["USD", "ZiG"]
    predicted_unit_price: str
    confidence_low: str
    confidence_high: str
    market_guide_low: str
    market_guide_high: str
    delta_vs_midpoint_pct: float
    spoilage_risk: Literal["low", "medium", "high"]
    bay_stress: Literal["calm", "busy", "congested"]
    advisory_summary: str
    top_drivers: list[MLDriver]


class MLOfferCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str = Field(min_length=1, max_length=16)
    proposed_unit_price: str = Field(min_length=1, max_length=24, pattern=r"^\d+(\.\d{1,4})?$")
    quantity: int = Field(ge=1, le=10_000)
    role: Literal["buyer", "seller"]
    turn_number: int = Field(default=1, ge=0, le=50)
    language: Language = "en"


class MLOfferCheckResponse(BaseModel):
    scenario_id: str
    currency: Literal["USD", "ZiG"]
    is_anomaly: bool
    anomaly_severity: Literal["none", "caution", "extreme"]
    anomaly_score: float
    z_score: float
    suspected_total_confusion: bool
    suggested_unit_price: str | None
    deal_probability: float
    posture: Literal["strong", "balanced", "risky"]
    advisory_message: str


class MLDatasetColumn(BaseModel):
    name: str
    description: str


class MLDatasetSampleResponse(BaseModel):
    total_rows: int
    returned_rows: int
    columns: list[MLDatasetColumn]
    rows: list[dict[str, str | int | float]]
