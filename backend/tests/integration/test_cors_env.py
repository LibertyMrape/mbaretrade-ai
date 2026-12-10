"""Review L1: CORS_ORIGINS comes from the merged env (process env over repo .env); '*' is dropped."""

from app.api import main


def test_cors_origins_read_from_merged_env(monkeypatch, briefs, tmp_path):
    monkeypatch.setattr(main, "_env", lambda: {"CORS_ORIGINS": "http://a.test, *, http://b.test"})
    app = main.create_app(briefs, provider_factory=lambda: None, auth_db_path=tmp_path / "u.db")
    assert app.state.cors_origins == frozenset({"http://a.test", "http://b.test"})
