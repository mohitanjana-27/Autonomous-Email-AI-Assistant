"""OAuth authorization and encrypted local storage for the test account."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import date
from pathlib import Path

import keyring
import requests
from cryptography.fernet import Fernet, InvalidToken
from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from app.audit import audit_operation
from app.config import GMAIL_READONLY_SCOPE, Settings

SERVICE = "autonomous-email-ai-assistant"
PROFILE_URL = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
TOKEN_URI = "https://oauth2.googleapis.com/token"


class AccountError(RuntimeError):
    """Safe account error suitable for display without credential details."""


class ReconnectRequired(AccountError):
    """Authorization is no longer usable; the owner must reconnect."""


def _pending_path(settings: Settings) -> Path:
    return settings.google_client_secret_file.parent / "disconnect-pending"


def _require_active(settings: Settings) -> None:
    if _pending_path(settings).exists():
        raise AccountError("Disconnect pending. Retry disconnect before reconnecting or reading.")


def _mark_disconnect_pending(settings: Settings) -> None:
    path = _pending_path(settings)
    if path.parent.stat().st_mode & 0o077:
        raise AccountError("Credential directory must have owner-only permissions.")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        os.close(fd)
    except OSError:
        raise AccountError("Unable to record pending disconnect.") from None


def _check_grant(credentials: Credentials) -> None:
    scopes = credentials.granted_scopes
    if scopes is None:
        # OAuth permits omission of scope when it equals the requested scope.
        scopes = credentials.scopes
    if set(scopes or ()) != {GMAIL_READONLY_SCOPE}:
        raise AccountError("Google granted an unexpected scope set.")
    if not credentials.refresh_token:
        raise AccountError("No refresh token received; reconnect is required.")
    if credentials.token_uri != TOKEN_URI:
        raise AccountError("Unexpected OAuth token endpoint.")


def _verify_account(settings: Settings, credentials: Credentials) -> None:
    """Verify identity only; never retrieve messages from the REST API."""
    _check_grant(credentials)
    # The published MCP toolset lacks a profile tool. Disable this temporary
    # identity-only route when the new Workspace AI access rules take effect.
    if date.today() >= date(2027, 2, 1):
        raise AccountError("Identity verification route requires review before reconnecting.")
    try:
        response = requests.get(
            PROFILE_URL,
            headers={"Authorization": f"Bearer {credentials.token}"},
            params={"fields": "emailAddress"},
            timeout=15,
            allow_redirects=False,
        )
        if response.status_code == 401:
            raise ReconnectRequired("Google rejected the access token; reconnect required.")
        if response.status_code != 200:
            raise AccountError("Google could not verify the connected account.")
        email = response.json().get("emailAddress", "")
    except (requests.RequestException, ValueError, AttributeError):
        raise AccountError("Google could not verify the connected account.") from None
    if not isinstance(email, str) or email.casefold() != settings.google_account_email.casefold():
        raise AccountError("Incorrect Google account. Reconnect using the dedicated test account.")


def verify_account(settings: Settings, credentials: Credentials) -> None:
    with audit_operation(settings, "verify_account"):
        _verify_account(settings, credentials)


class TokenStore:
    """Encrypt tokens with a Keychain-held key before writing a private file."""

    def __init__(self, settings: Settings):
        self.path = settings.google_client_secret_file.parent / "oauth-token.enc"
        self.account = settings.google_account_email.casefold()

    def _cipher(self, *, create: bool = False) -> Fernet:
        if type(keyring.get_keyring()).__module__ != "keyring.backends.macOS":
            raise AccountError("macOS Keychain is required for secure token storage.")
        key = keyring.get_password(SERVICE, self.account)
        if key is None:
            if not create:
                raise AccountError("Token encryption key missing; reconnect required.")
            key = Fernet.generate_key().decode("ascii")
            keyring.set_password(SERVICE, self.account, key)
        return Fernet(key.encode("ascii"))

    def save(self, credentials: Credentials) -> None:
        _check_grant(credentials)
        # Preserve the effective grant across restarts.
        info = json.loads(credentials.to_json())
        info["scopes"] = list(credentials.granted_scopes or credentials.scopes or ())
        payload = self._cipher(create=True).encrypt(json.dumps(info).encode())
        if self.path.parent.stat().st_mode & 0o077:
            raise AccountError("Credential directory must have owner-only permissions.")
        fd, temporary = tempfile.mkstemp(dir=self.path.parent, prefix=".oauth-")
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            Path(temporary).unlink(missing_ok=True)

    def load(self) -> Credentials:
        if not self.path.exists():
            raise AccountError("Not connected. Run the connect command.")
        try:
            if self.path.is_symlink() or self.path.stat().st_mode & 0o077:
                raise AccountError("Stored token file must have owner-only permissions.")
            data = json.loads(self._cipher().decrypt(self.path.read_bytes()))
            credentials = Credentials.from_authorized_user_info(data)
            _check_grant(credentials)
            return credentials
        except (InvalidToken, ValueError, OSError, KeyError, keyring.errors.KeyringError):
            raise AccountError("Stored credentials cannot be loaded; reconnect required.") from None

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)


def connect(settings: Settings) -> Credentials:
    """Authorize interactively, check identity and scope, then persist."""
    _require_active(settings)
    with audit_operation(settings, "connect"):
        return _connect(settings)


def _connect(settings: Settings) -> Credentials:
    try:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(settings.google_client_secret_file),
            scopes=list(settings.google_oauth_scopes),
            autogenerate_code_verifier=True,
        )
        credentials = flow.run_local_server(
            host="127.0.0.1",
            port=0,
            timeout_seconds=180,
            authorization_prompt_message="Complete Google sign-in in your browser.",
            prompt="consent",
            login_hint=settings.google_account_email,
            access_type="offline",
        )
    except Exception:
        raise AccountError("OAuth sign-in failed or was cancelled. Please reconnect.") from None
    verify_account(settings, credentials)
    TokenStore(settings).save(credentials)
    return credentials


def connected_credentials(settings: Settings, *, force_refresh: bool = False) -> Credentials:
    """Refresh if necessary, verify identity before reading, and save updates."""
    _require_active(settings)
    store = TokenStore(settings)
    credentials = store.load()
    refreshed = force_refresh or not credentials.valid
    if refreshed:
        with audit_operation(settings, "refresh"):
            try:
                credentials.refresh(Request())
            except RefreshError as exc:
                if exc.retryable:
                    raise AccountError("Temporary Google refresh failure; retry later.") from None
                raise ReconnectRequired("Google authorization expired or was revoked; reconnect required.") from None
            except TransportError:
                raise AccountError("Temporary Google refresh failure; retry later.") from None
            except Exception:
                raise AccountError("Google authorization refresh failed; reconnect required.") from None
            verify_account(settings, credentials)
            store.save(credentials)
    else:
        verify_account(settings, credentials)
    return credentials


def disconnect(settings: Settings) -> None:
    """Block reads immediately; revoke before removing the stored token."""
    store = TokenStore(settings)
    credentials = store.load()
    _mark_disconnect_pending(settings)
    with audit_operation(settings, "disconnect"):
        try:
            response = requests.post(
                REVOKE_URL,
                data={"token": credentials.refresh_token},
                timeout=15,
                allow_redirects=False,
            )
        except requests.RequestException:
            raise AccountError("Revocation could not be confirmed; retry disconnect or revoke in Google Account.") from None
        if response.status_code != 200:
            raise AccountError("Revocation could not be confirmed; retry disconnect or revoke in Google Account.")
        store.clear()
        _pending_path(settings).unlink(missing_ok=True)


def confirm_external_revocation(settings: Settings) -> None:
    """Forget local credentials only after the owner confirms external revocation."""
    if not _pending_path(settings).exists():
        raise AccountError("No pending disconnect to resolve.")
    with audit_operation(settings, "confirm_revoked"):
        TokenStore(settings).clear()
        _pending_path(settings).unlink(missing_ok=True)
