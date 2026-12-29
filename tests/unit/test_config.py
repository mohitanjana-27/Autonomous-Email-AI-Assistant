from pathlib import Path

import pytest

from app.config import (
    GOOGLE_GMAIL_MCP_ENDPOINT,
    GMAIL_READONLY_SCOPE,
    ConfigurationError,
    load_settings,
)


@pytest.fixture
def configured_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr("app.config.load_dotenv", lambda **kwargs: None)
    credentials = tmp_path / "client_secret.json"
    credentials.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET_FILE", str(credentials))
    monkeypatch.setenv("GOOGLE_ACCOUNT_EMAIL", "owner@example.invalid")
    monkeypatch.setenv("GOOGLE_OAUTH_SCOPES", GMAIL_READONLY_SCOPE)
    monkeypatch.setenv("GOOGLE_GMAIL_MCP_ENDPOINT", GOOGLE_GMAIL_MCP_ENDPOINT)
    return credentials


def test_loads_valid_settings(configured_environment: Path) -> None:
    settings = load_settings()

    assert settings.google_client_secret_file == configured_environment.resolve()
    assert settings.google_account_email == "owner@example.invalid"
    assert settings.google_oauth_scopes == (GMAIL_READONLY_SCOPE,)
    assert settings.google_gmail_mcp_endpoint == GOOGLE_GMAIL_MCP_ENDPOINT


def test_rejects_missing_setting(
    configured_environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GOOGLE_ACCOUNT_EMAIL")

    with pytest.raises(ConfigurationError, match="GOOGLE_ACCOUNT_EMAIL"):
        load_settings()


def test_rejects_invalid_email(
    configured_environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GOOGLE_ACCOUNT_EMAIL", "not-an-email")

    with pytest.raises(ConfigurationError, match="valid email address"):
        load_settings()


def test_rejects_additional_oauth_scope(
    configured_environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(
        "GOOGLE_OAUTH_SCOPES",
        f"{GMAIL_READONLY_SCOPE},https://www.googleapis.com/auth/gmail.send",
    )

    with pytest.raises(ConfigurationError, match="only the Gmail read-only scope"):
        load_settings()


def test_rejects_unapproved_endpoint(
    configured_environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GOOGLE_GMAIL_MCP_ENDPOINT", "https://example.invalid/mcp")

    with pytest.raises(ConfigurationError, match="approved Google Gmail MCP endpoint"):
        load_settings()


def test_rejects_missing_credentials_file(
    configured_environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(
        "GOOGLE_CLIENT_SECRET_FILE", str(configured_environment.parent / "missing.json")
    )

    with pytest.raises(ConfigurationError, match="existing absolute file"):
        load_settings()

def test_rejects_placeholder_account(configured_environment: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_ACCOUNT_EMAIL", "your-dedicated-test-account@gmail.com")
    with pytest.raises(ConfigurationError, match="valid email address"):
        load_settings()
