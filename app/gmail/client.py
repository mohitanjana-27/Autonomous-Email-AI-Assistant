"""Restricted Gmail MCP client for the interactive synthetic mailbox demo."""

import json
import re
from datetime import datetime, timedelta, timezone

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, TextContent

from app.accounts import AccountError, connected_credentials
from app.config import GOOGLE_GMAIL_MCP_ENDPOINT, Settings

_ALLOWED = {"search_threads", "get_thread", "get_message"}
_PROVIDER_CODES = {
    "UNAUTHENTICATED", "PERMISSION_DENIED", "INVALID_ARGUMENT",
    "RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE_EXCEEDED",
    "NOT_FOUND", "FAILED_PRECONDITION", "INTERNAL",
}


def _safe_failure(error: BaseException) -> str:
    """Report exception types and status codes only; never dump response data."""
    if isinstance(error, BaseExceptionGroup):
        return "; ".join(_safe_failure(child) for child in error.exceptions)
    if isinstance(error, AccountError):
        return str(error)
    if isinstance(error, httpx2.HTTPStatusError):
        return f"HTTP {error.response.status_code}"
    return type(error).__name__


def _provider_code(result) -> str:
    # Match only fixed, known provider status identifiers, not arbitrary text.
    for part in getattr(result, "content", []):
        if isinstance(part, TextContent):
            for code in re.findall(r"\b[A-Z_]{5,}\b", part.text):
                if code in _PROVIDER_CODES:
                    return code
                lowered = part.text.casefold()
            for phrase, label in (
                ("invalid token", "invalid token"),
                ("invalid argument", "invalid argument"),
                ("permission denied", "permission denied"),
                ("not enabled", "API not enabled"),
                ("unauthorized", "unauthorized"),
                ("quota", "quota error"),
            ):
                if phrase in lowered:
                    return label
    return "unspecified tool error"


async def _call(session, name: str, arguments: dict) -> dict:
    if name not in _ALLOWED:
        raise AccountError("Gmail tool is not allowed.")
    result = await session.call_tool(name, arguments)
    if not isinstance(result, CallToolResult):
        raise AccountError("Unexpected Gmail MCP result type.")
    if result.is_error:
        raise AccountError(f"Gmail MCP {name} failed: {_provider_code(result)}.")
    data = result.structured_content
    if data is None:
        try:
            if len(result.content) != 1 or not isinstance(result.content[0], TextContent):
                raise ValueError
            data = json.loads(result.content[0].text)
        except (ValueError, TypeError):
            raise AccountError("Unexpected Gmail MCP response.") from None
    if not isinstance(data, dict):
        raise AccountError("Unexpected Gmail MCP response.")
    return data


def _eligible(message: dict, cutoff: datetime) -> bool:
    labels = set(message.get("labelIds", []))
    if "INBOX" not in labels or labels & {"SPAM", "TRASH", "DRAFT"}:
        return False
    try:
        stamp = message.get("internalDate")
        received = (
            datetime.fromtimestamp(int(stamp) / 1000, timezone.utc)
            if stamp is not None
            else datetime.fromisoformat(message["date"].replace("Z", "+00:00"))
        )
        return cutoff <= received <= datetime.now(timezone.utc)
    except (ValueError, TypeError, KeyError, OverflowError, OSError):
        return False


async def read_recent(session, limit: int = 5) -> list[dict]:
    if not 1 <= limit <= 5:
        raise ValueError("Demo limit must be between 1 and 5.")
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    messages = []
    seen = set()
    page = None
    pages = set()
    # Bound the interactive demo, not a completeness guarantee.
    for _ in range(5):
        args = {"query": "in:inbox newer_than:7d",
                "pageSize": 10, "view": "THREAD_VIEW_IDS_ONLY"}
        if page:
            args["pageToken"] = page
        result = await _call(session, "search_threads", args)
        for thread in result.get("threads", []):
            thread_data = await _call(session, "get_thread", {
                "threadId": thread["id"], "messageFormat": "METADATA_ONLY",
            })
            for message in reversed(thread_data.get("messages", [])):
                mid = message.get("id")
                if not mid or mid in seen or not _eligible(message, cutoff):
                    continue
                seen.add(mid)
                full = await _call(session, "get_message", {
                    "messageId": mid, "messageFormat": "PLAIN_TEXT",
                })
                if full.get("id") == mid and _eligible(full, cutoff):
                    messages.append(full)
                    if len(messages) == limit:
                        return messages
        page = result.get("nextPageToken")
        if not page:
            break
        if page in pages:
            raise AccountError("Gmail MCP repeated a page token.")
        pages.add(page)
    return messages


async def demo_messages(settings: Settings, limit: int = 5) -> list[dict]:
    if settings.google_gmail_mcp_endpoint != GOOGLE_GMAIL_MCP_ENDPOINT:
        raise AccountError("Unexpected Gmail MCP endpoint.")
    credentials = connected_credentials(settings)
    stage = "opening transport"
    try:
        async with httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {credentials.token}"},
            timeout=30,
            follow_redirects=False,
        ) as http:
            async with streamable_http_client(
                settings.google_gmail_mcp_endpoint, http_client=http
            ) as (reader, writer):
                async with ClientSession(reader, writer, read_timeout_seconds=30) as session:
                    stage = "initializing session"
                    await session.initialize()
                    stage = "searching and reading messages"
                    return await read_recent(session, limit)
    except Exception as exc:
        raise AccountError(f"Gmail MCP failed while {stage}: {_safe_failure(exc).rstrip(chr(46))}.") from None
