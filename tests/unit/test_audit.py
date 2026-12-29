import json

import pytest

from app.audit import AuditError, audit_operation, recent_audit
from app.config import GMAIL_READONLY_SCOPE, GOOGLE_GMAIL_MCP_ENDPOINT, Settings


@pytest.fixture
def settings(tmp_path):
    tmp_path.chmod(0o700)
    return Settings(tmp_path / "client_secret.json", "private@example.invalid",
                    (GMAIL_READONLY_SCOPE,), GOOGLE_GMAIL_MCP_ENDPOINT)


def test_audit_pair_and_no_secrets(settings):
    with audit_operation(settings, "connect"):
        pass
    records = recent_audit(settings)
    assert [r["outcome"] for r in records] == ["started", "succeeded"]
    assert records[0]["attempt_id"] == records[1]["attempt_id"]
    assert records[1]["elapsed_ms"] >= 0
    assert "private@example.invalid" not in json.dumps(records)
    path = settings.google_client_secret_file.parent / "connection-audit.jsonl"
    assert path.stat().st_mode & 0o077 == 0


def test_failure_logs_no_exception_content(settings):
    with pytest.raises(RuntimeError, match="private token"):
        with audit_operation(settings, "refresh"):
            raise RuntimeError("private token")
    records = recent_audit(settings)
    assert records[-1]["outcome"] == "failed"
    assert "private token" not in json.dumps(records)


def test_unsafe_audit_file_blocks_operation(settings):
    path = settings.google_client_secret_file.parent / "connection-audit.jsonl"
    path.write_text("")
    path.chmod(0o644)
    with pytest.raises(AuditError, match="owner-only"):
        with audit_operation(settings, "connect"):
            pytest.fail("unauditable operation should not run")


def test_symlink_audit_path_rejected(settings):
    path = settings.google_client_secret_file.parent / "connection-audit.jsonl"
    other = path.with_name("other")
    other.write_text("untouched")
    path.symlink_to(other)
    with pytest.raises(AuditError):
        with audit_operation(settings, "connect"):
            pytest.fail("unsafe audit path")
    assert other.read_text() == "untouched"
