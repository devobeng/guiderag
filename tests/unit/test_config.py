import pytest

from guiderag.config import Settings


def test_env_vars_override_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GUIDERAG_ENV", "staging")
    monkeypatch.setenv("GUIDERAG_API_PORT", "9000")
    monkeypatch.setenv("GUIDERAG_ANTHROPIC_API_KEY", "sk-test")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.env == "staging"
    assert s.api_port == 9000
    assert s.anthropic_api_key is not None
    assert s.anthropic_api_key.get_secret_value() == "sk-test"
    assert "sk-test" not in repr(s)


def test_invalid_port_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GUIDERAG_API_PORT", "70000")
    with pytest.raises(ValueError, match="api_port"):
        Settings(_env_file=None)  # type: ignore[call-arg]
