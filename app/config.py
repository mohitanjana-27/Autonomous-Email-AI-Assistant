"""Validated runtime configuration for the local Gmail assistant."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GOOGLE_GMAIL_MCP_ENDPOINT = "https://gmailmcp.googleapis.com/mcp/v1"
_EMAIL_PATTERN = re.compile(r"^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$")


class ConfigurationError(ValueError):
    """Raised when required application settings are missing or invalid."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Validated settings required to connect to the approved test mailbox."""

    google_client_secret_file: Path
    google_account_email: str
    google_oauth_scopes: tuple[str, ...]
    google_gmail_mcp_endpoint: str


def load_settings(env_file: str | Path | None = None) -> Settings:
    """Load and validate settings from the environment and optional dotenv file.

    Existing process environment variables take precedence over values in the
    dotenv file. No credential file contents are read here.
    """
    if env_file is None:
        load_dotenv(override=False)
    else:
        load_dotenv(dotenv_path=env_file, override=False)

    credential_value = os.getenv("GOOGLE_CLIENT_SECRET_FILE", "").strip()
    account_email = os.getenv("GOOGLE_ACCOUNT_EMAIL", "").strip()
    scopes_value = os.getenv("GOOGLE_OAUTH_SCOPES", "").strip()
    endpoint = os.getenv("GOOGLE_GMAIL_MCP_ENDPOINT", "").strip()

    missing = [
        name
        for name, value in (
            ("GOOGLE_CLIENT_SECRET_FILE", credential_value),
            ("GOOGLE_ACCOUNT_EMAIL", account_email),
            ("GOOGLE_OAUTH_SCOPES", scopes_value),
            ("GOOGLE_GMAIL_MCP_ENDPOINT", endpoint),
        )
        if not value
    ]
    if missing:
        raise ConfigurationError("Missing required settings: " + ", ".join(missing))

    credential_path = Path(credential_value).expanduser()
    if not credential_path.is_absolute() or not credential_path.is_file():
        raise ConfigurationError(
            "GOOGLE_CLIENT_SECRET_FILE must point to an existing absolute file outside the repository"
        )
    credential_path = credential_path.resolve()
    repository_root = Path(__file__).resolve().parents[1]
    if credential_path.is_relative_to(repository_root):
        raise ConfigurationError(
            "GOOGLE_CLIENT_SECRET_FILE must point to an existing absolute file outside the repository"
        )

    if (not _EMAIL_PATTERN.fullmatch(account_email)
            or account_email.casefold() == "your-dedicated-test-account@gmail.com"):
        raise ConfigurationError("GOOGLE_ACCOUNT_EMAIL must be a valid email address")

    scopes = tuple(scope.strip() for scope in scopes_value.split(",") if scope.strip())
    if scopes != (GMAIL_READONLY_SCOPE,):
        raise ConfigurationError("GOOGLE_OAUTH_SCOPES must contain only the Gmail read-only scope")

    if endpoint != GOOGLE_GMAIL_MCP_ENDPOINT:
        raise ConfigurationError("GOOGLE_GMAIL_MCP_ENDPOINT must use the approved Google Gmail MCP endpoint")

    return Settings(
        google_client_secret_file=credential_path,
        google_account_email=account_email,
        google_oauth_scopes=scopes,
        google_gmail_mcp_endpoint=endpoint,
    )
