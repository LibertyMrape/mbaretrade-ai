"""Integration & security tests for /api/ml/* endpoints (ADR-0008, Contract v1.5)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.ratelimit import RateLimitConfig
from app.domain.trading.brief import Role
from tests.integration.auth_helpers import make_app, signed_in_client


def test_ml_endpoints_require_authentication(auth_app):
    anon = TestClient(auth_app)
    assert anon.get("/api/ml/overview").status_code == 401
    assert anon.get("/api/ml/dataset/sample").status_code == 401
    r_f = anon.post(
        "/api/ml/forecast",
        headers={"X-MBT-CSRF": "1"},
        json={
            "scenario_id": "MB01",
            "season_month": 6,
            "lorry_arrivals": 30,
            "rainfall_index": 1.0,
            "fuel_index": 1.0,
            "spoilage_hours": 12,
            "bay_occupancy_pct": 55,
        },
    )
    assert r_f.status_code == 401
    r_c = anon.post(
        "/api/ml/check-offer",
        headers={"X-MBT-CSRF": "1"},
        json={
            "scenario_id": "MB06",
            "proposed_unit_price": "150",
            "quantity": 17,
            "role": "buyer",
        },
    )
    assert r_c.status_code == 401


def test_ml_post_endpoints_require_csrf(auth_app):
    c = signed_in_client(auth_app)
    c.headers.pop("X-MBT-CSRF", None)
    r = c.post(
        "/api/ml/check-offer",
        json={
            "scenario_id": "MB01",
            "proposed_unit_price": "9.50",
            "quantity": 10,
            "role": "buyer",
        },
    )
    assert r.status_code == 403
    assert r.json()["error"] == "csrf_failed"


def test_ml_overview_trilingual_and_no_secret_leak(client, briefs):
    for lang in ("en", "sn", "nd"):
        r = client.get(f"/api/ml/overview?language={lang}")
        assert r.status_code == 200
        body = r.json()
        assert body["dataset"]["market_rows"] == 3000
        assert body["dataset"]["negotiation_rows"] == 1500
        assert body["dataset"]["commodities"] == 10
        assert set(body["models"].keys()) == {"price_forecaster", "deal_classifier", "anomaly_detector"}
        assert body["models"]["price_forecaster"]["metrics"]["r2"] >= 0.65
        assert body["models"]["deal_classifier"]["metrics"]["roc_auc"] >= 0.80
        assert len(body["smart_city_pulse"]) == 10
        assert len(body["nds2_kpis"]) == 4
        assert body["advisory_disclaimer"]

        raw = r.text
        for sc in briefs.scenarios.values():
            buyer_lim = str(sc.brief_for(Role.BUYER).reservation.reveal_to_policy())
            seller_lim = str(sc.brief_for(Role.SELLER).reservation.reveal_to_policy())
            assert buyer_lim not in raw
            assert seller_lim not in raw


def test_ml_forecast_usd_zig_and_errors(client):
    r_usd = client.post(
        "/api/ml/forecast",
        json={
            "scenario_id": "MB01",
            "season_month": 5,
            "lorry_arrivals": 36,
            "rainfall_index": 1.0,
            "fuel_index": 1.05,
            "spoilage_hours": 18,
            "bay_occupancy_pct": 62,
            "language": "sn",
        },
    )
    assert r_usd.status_code == 200
    b_usd = r_usd.json()
    assert b_usd["currency"] == "USD"
    assert len(b_usd["predicted_unit_price"].split(".")[1]) == 2
    assert b_usd["top_drivers"]

    r_zig = client.post(
        "/api/ml/forecast",
        json={
            "scenario_id": "MB02",
            "season_month": 11,
            "lorry_arrivals": 18,
            "rainfall_index": 1.4,
            "fuel_index": 1.25,
            "spoilage_hours": 36,
            "bay_occupancy_pct": 88,
            "language": "nd",
        },
    )
    assert r_zig.status_code == 200
    b_zig = r_zig.json()
    assert b_zig["currency"] == "ZiG"
    assert b_zig["bay_stress"] == "congested"

    r_404 = client.post(
        "/api/ml/forecast",
        json={
            "scenario_id": "P99",
            "season_month": 6,
            "lorry_arrivals": 20,
            "rainfall_index": 1.0,
            "fuel_index": 1.0,
            "spoilage_hours": 12,
            "bay_occupancy_pct": 50,
        },
    )
    assert r_404.status_code == 404
    assert r_404.json()["error"] == "scenario_not_found"

    r_422 = client.post(
        "/api/ml/forecast",
        json={
            "scenario_id": "MB01",
            "season_month": 15,
            "lorry_arrivals": 20,
            "rainfall_index": 1.0,
            "fuel_index": 1.0,
            "spoilage_hours": 12,
            "bay_occupancy_pct": 50,
        },
    )
    assert r_422.status_code == 422


def test_ml_check_offer_catches_total_vs_unit_fat_finger_trilingual(client):
    for lang in ("en", "sn", "nd"):
        r = client.post(
            "/api/ml/check-offer",
            json={
                "scenario_id": "MB06",
                "proposed_unit_price": "150.00",
                "quantity": 17,
                "role": "buyer",
                "turn_number": 1,
                "language": lang,
            },
        )
        assert r.status_code == 200
        body = r.json()
        assert body["currency"] == "USD"
        assert body["is_anomaly"] is True
        assert body["anomaly_severity"] == "extreme"
        assert body["suspected_total_confusion"] is True
        assert body["suggested_unit_price"] == "8.82"
        assert "8.82" in body["advisory_message"]

    r_zero = client.post(
        "/api/ml/check-offer",
        json={
            "scenario_id": "MB06",
            "proposed_unit_price": "0",
            "quantity": 5,
            "role": "buyer",
        },
    )
    assert r_zero.status_code == 422


def test_ml_dataset_sample_filtering_and_validation(client):
    r = client.get("/api/ml/dataset/sample?limit=10&scenario_id=MB02")
    assert r.status_code == 200
    body = r.json()
    assert body["returned_rows"] == 10
    assert body["total_rows"] == 300
    assert all(row["scenario_id"] == "MB02" for row in body["rows"])

    assert client.get("/api/ml/dataset/sample?limit=500").status_code == 422
    assert client.get("/api/ml/dataset/sample?scenario_id=NOPE").status_code == 404


def test_ml_rate_limit(briefs, tmp_path):
    app = make_app(briefs, tmp_path, rate_limits=RateLimitConfig(ml_per_min=2))
    c = signed_in_client(app)
    assert c.get("/api/ml/overview").status_code == 200
    assert c.get("/api/ml/overview").status_code == 200
    r3 = c.get("/api/ml/overview")
    assert r3.status_code == 429
    assert r3.json()["error"] == "rate_limited"
    assert int(r3.headers["Retry-After"]) >= 1
