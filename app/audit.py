"""Private, metadata-only connection audit trail for the local owner."""

from __future__ import annotations

import json
import os
import stat
import time
import uuid
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.config import Settings

_EVENTS = {"connect", "verify_account", "refresh", "disconnect", "confirm_revoked", "read"}
_OUTCOMES = {"started", "succeeded", "failed"}


class AuditError(RuntimeError):
    """The local audit trail could not be safely accessed."""


def _open_private(path: Path, flags: int) -> int:
    fd = None
    try:
        parent = path.parent.stat()
        if parent.st_uid != os.getuid() or parent.st_mode & 0o077:
            raise AuditError("Audit directory must be owned by you with owner-only permissions.")
        fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise AuditError("Audit file must be an owner-only regular file.")
        return fd
    except OSError:
        if fd is not None:
            os.close(fd)
        raise AuditError("Local audit trail is unavailable.") from None
    except AuditError:
        if fd is not None:
            os.close(fd)
        raise


def _append(settings: Settings, event: str, outcome: str, attempt: str, elapsed_ms: int = 0) -> None:
    if event not in _EVENTS or outcome not in _OUTCOMES:
        raise ValueError("Unknown audit event or outcome.")
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "attempt_id": attempt,
        "actor": "local_owner",
        "account_id": "test_mailbox",
        "event": event,
        "outcome": outcome,
        "elapsed_ms": elapsed_ms,
    }
    path = settings.google_client_secret_file.parent / "connection-audit.jsonl"
    fd = _open_private(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
    try:
        with os.fdopen(fd, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, separators=(",", ":")) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        raise AuditError("Local audit trail could not be written.") from None


@contextmanager
def audit_operation(settings: Settings, event: str):
    attempt = uuid.uuid4().hex
    started = time.monotonic()
    _append(settings, event, "started", attempt)
    try:
        yield
    except BaseException:
        _append(settings, event, "failed", attempt, int((time.monotonic() - started) * 1000))
        raise
    else:
        _append(settings, event, "succeeded", attempt, int((time.monotonic() - started) * 1000))


def recent_audit(settings: Settings, limit: int = 25) -> list[dict]:
    path = settings.google_client_secret_file.parent / "connection-audit.jsonl"
    if not path.exists():
        return []
    fd = _open_private(path, os.O_RDONLY)
    try:
        with os.fdopen(fd, encoding="utf-8") as stream:
            return [json.loads(line) for line in deque(stream, maxlen=limit)]
    except (OSError, ValueError):
        raise AuditError("Local audit trail could not be read.") from None
