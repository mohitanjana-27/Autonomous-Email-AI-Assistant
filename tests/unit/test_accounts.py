from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from google.oauth2.credentials import Credentials

from app import accounts
from app.config import GMAIL_READONLY_SCOPE, GOOGLE_GMAIL_MCP_ENDPOINT, Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    class DemoDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 29)
    monkeypatch.setattr(accounts, "date", DemoDate)
    path = tmp_path / "client_secret.json"
    path.write_text("{}")
    tmp_path.chmod(0o700)
    return Settings(path, "test@example.invalid", (GMAIL_READONLY_SCOPE,), GOOGLE_GMAIL_MCP_ENDPOINT)


def credential(scopes=(GMAIL_READONLY_SCOPE,)):
    return Credentials(
        token="fake-access-token", refresh_token="fake-refresh-token",
        token_uri=accounts.TOKEN_URI, client_id="fake-client", client_secret="fake-secret",
        scopes=scopes, expiry=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1),
        granted_scopes=scopes,
    )


def test_wrong_account(settings, monkeypatch):
    monkeypatch.setattr(accounts.requests, "get", Mock(return_value=SimpleNamespace(
        status_code=200, json=lambda: {"emailAddress": "wrong@example.invalid"}
    )))
    with pytest.raises(accounts.AccountError, match="Incorrect Google account"):
        accounts.verify_account(settings, credential())


def test_unexpected_scope_never_checks_profile(settings, monkeypatch):
    get = Mock()
    monkeypatch.setattr(accounts.requests, "get", get)
    with pytest.raises(accounts.AccountError, match="unexpected scope"):
        accounts.verify_account(settings, credential(("https://mail.google.com/",)))
    get.assert_not_called()


def test_connect_enables_pkce_and_validates_before_save(settings, monkeypatch):
    flow = Mock()
    creds = credential()
    flow.run_local_server.return_value = creds
    factory = Mock(return_value=flow)
    monkeypatch.setattr(accounts.InstalledAppFlow, "from_client_secrets_file", factory)
    verify = Mock()
    store = Mock()
    monkeypatch.setattr(accounts, "verify_account", verify)
    monkeypatch.setattr(accounts, "TokenStore", Mock(return_value=store))
    assert accounts.connect(settings) is creds
    assert factory.call_args.kwargs["autogenerate_code_verifier"] is True
    assert flow.run_local_server.call_args.kwargs["host"] == "127.0.0.1"
    verify.assert_called_once_with(settings, creds)
    store.save.assert_called_once_with(creds)


def test_wrong_account_not_saved(settings, monkeypatch):
    flow = Mock()
    flow.run_local_server.return_value = credential()
    monkeypatch.setattr(accounts.InstalledAppFlow, "from_client_secrets_file", Mock(return_value=flow))
    monkeypatch.setattr(accounts, "verify_account", Mock(side_effect=accounts.AccountError("Incorrect account")))
    store = Mock()
    monkeypatch.setattr(accounts, "TokenStore", Mock(return_value=store))
    with pytest.raises(accounts.AccountError, match="Incorrect account"):
        accounts.connect(settings)
    store.save.assert_not_called()


def test_token_encrypted_round_trip(settings, monkeypatch):
    from cryptography.fernet import Fernet
    cipher = Fernet(Fernet.generate_key())
    monkeypatch.setattr(accounts.TokenStore, "_cipher", lambda self, **kw: cipher)
    store = accounts.TokenStore(settings)
    store.save(credential())
    assert b"fake-refresh-token" not in store.path.read_bytes()
    assert store.path.stat().st_mode & 0o077 == 0
    assert store.load().refresh_token == "fake-refresh-token"


def test_refresh_error_requires_reconnect(settings, monkeypatch):
    creds = Mock(valid=False)
    creds.refresh.side_effect = RuntimeError("secret detail")
    store = Mock()
    store.load.return_value = creds
    monkeypatch.setattr(accounts, "TokenStore", Mock(return_value=store))
    verify = Mock()
    monkeypatch.setattr(accounts, "verify_account", verify)
    with pytest.raises(accounts.AccountError, match="reconnect required"):
        accounts.connected_credentials(settings)
    verify.assert_not_called()
    store.save.assert_not_called()


def test_disconnect_revokes_before_clear(settings, monkeypatch):
    store = Mock()
    store.load.return_value = credential()
    monkeypatch.setattr(accounts, "TokenStore", Mock(return_value=store))
    post = Mock(return_value=SimpleNamespace(status_code=200))
    monkeypatch.setattr(accounts.requests, "post", post)
    accounts.disconnect(settings)
    assert post.call_args.kwargs["data"]["token"] == "fake-refresh-token"
    store.clear.assert_called_once()

def test_successful_refresh_rechecks_identity_and_saves(settings, monkeypatch):
    creds = Mock(valid=False)
    store = Mock()
    store.load.return_value = creds
    monkeypatch.setattr(accounts, "TokenStore", Mock(return_value=store))
    verify = Mock()
    monkeypatch.setattr(accounts, "verify_account", verify)
    assert accounts.connected_credentials(settings) is creds
    creds.refresh.assert_called_once()
    verify.assert_called_once_with(settings, creds)
    store.save.assert_called_once_with(creds)


def test_failed_revocation_keeps_local_token(settings, monkeypatch):
    store = Mock()
    store.load.return_value = credential()
    monkeypatch.setattr(accounts, "TokenStore", Mock(return_value=store))
    monkeypatch.setattr(accounts.requests, "post", Mock(return_value=SimpleNamespace(status_code=503)))
    with pytest.raises(accounts.AccountError, match="Revocation could not be confirmed"):
        accounts.disconnect(settings)
    store.clear.assert_not_called()

def test_identity_route_stops_at_policy_deadline(settings, monkeypatch):
    class DeadlineDate(date):
        @classmethod
        def today(cls):
            return cls(2027, 2, 1)
    monkeypatch.setattr(accounts, "date", DeadlineDate)
    get = Mock()
    monkeypatch.setattr(accounts.requests, "get", get)
    with pytest.raises(accounts.AccountError, match="requires review"):
        accounts.verify_account(settings, credential())
    get.assert_not_called()


def test_force_refresh_even_when_token_valid(settings, monkeypatch):
    creds = Mock(valid=True)
    store = Mock()
    store.load.return_value = creds
    monkeypatch.setattr(accounts, "TokenStore", Mock(return_value=store))
    verify = Mock()
    monkeypatch.setattr(accounts, "verify_account", verify)
    assert accounts.connected_credentials(settings, force_refresh=True) is creds
    creds.refresh.assert_called_once()
    verify.assert_called_once_with(settings, creds)
    store.save.assert_called_once_with(creds)


def test_revoked_refresh_requires_reconnect(settings, monkeypatch):
    from google.auth.exceptions import RefreshError
    creds = Mock(valid=False)
    creds.refresh.side_effect = RefreshError("invalid_grant", {"error": "invalid_grant"})
    store = Mock()
    store.load.return_value = creds
    monkeypatch.setattr(accounts, "TokenStore", Mock(return_value=store))
    with pytest.raises(accounts.ReconnectRequired, match="reconnect required"):
        accounts.connected_credentials(settings)
    store.save.assert_not_called()


def test_temporary_refresh_failure_is_retryable(settings, monkeypatch):
    from google.auth.exceptions import RefreshError
    creds = Mock(valid=False)
    creds.refresh.side_effect = RefreshError("provider unavailable", retryable=True)
    store = Mock()
    store.load.return_value = creds
    monkeypatch.setattr(accounts, "TokenStore", Mock(return_value=store))
    with pytest.raises(accounts.AccountError, match="retry later") as exc:
        accounts.connected_credentials(settings)
    assert not isinstance(exc.value, accounts.ReconnectRequired)
    store.save.assert_not_called()


def test_profile_401_requires_reconnect(settings, monkeypatch):
    monkeypatch.setattr(accounts.requests, "get", Mock(return_value=SimpleNamespace(status_code=401)))
    with pytest.raises(accounts.ReconnectRequired, match="reconnect required"):
        accounts.verify_account(settings, credential())


def test_failed_disconnect_blocks_reads_and_reconnection(settings, monkeypatch):
    store = Mock()
    store.load.return_value = credential()
    monkeypatch.setattr(accounts, "TokenStore", Mock(return_value=store))
    post = Mock(return_value=SimpleNamespace(status_code=503))
    monkeypatch.setattr(accounts.requests, "post", post)
    with pytest.raises(accounts.AccountError, match="Revocation could not be confirmed"):
        accounts.disconnect(settings)
    assert accounts._pending_path(settings).exists()
    with pytest.raises(accounts.AccountError, match="Disconnect pending"):
        accounts.connected_credentials(settings)
    with pytest.raises(accounts.AccountError, match="Disconnect pending"):
        accounts.connect(settings)
    post.return_value.status_code = 200
    accounts.disconnect(settings)
    assert not accounts._pending_path(settings).exists()
    store.clear.assert_called_once()


def test_tampered_token_is_rejected(settings, monkeypatch):
    from cryptography.fernet import Fernet
    cipher = Fernet(Fernet.generate_key())
    monkeypatch.setattr(accounts.TokenStore, "_cipher", lambda self, **kw: cipher)
    store = accounts.TokenStore(settings)
    store.save(credential())
    store.path.write_bytes(b"tampered")
    with pytest.raises(accounts.AccountError, match="reconnect required"):
        store.load()


def test_not_connected_after_local_token_removed(settings, monkeypatch):
    from cryptography.fernet import Fernet
    cipher = Fernet(Fernet.generate_key())
    monkeypatch.setattr(accounts.TokenStore, "_cipher", lambda self, **kw: cipher)
    store = accounts.TokenStore(settings)
    store.save(credential())
    store.clear()
    with pytest.raises(accounts.AccountError, match="Not connected"):
        accounts.connected_credentials(settings)


def test_external_revocation_confirmation_requires_pending_disconnect(settings, monkeypatch):
    store = Mock()
    monkeypatch.setattr(accounts, "TokenStore", Mock(return_value=store))
    with pytest.raises(accounts.AccountError, match="No pending disconnect"):
        accounts.confirm_external_revocation(settings)
    store.clear.assert_not_called()
    accounts._mark_disconnect_pending(settings)
    accounts.confirm_external_revocation(settings)
    store.clear.assert_called_once()
    assert not accounts._pending_path(settings).exists()
