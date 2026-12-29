import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from mcp.types import CallToolResult, TextContent

from app.accounts import AccountError
from app.gmail.client import _call, read_recent


def test_write_tool_never_called():
    session = SimpleNamespace(call_tool=AsyncMock())
    with pytest.raises(AccountError, match="not allowed"):
        asyncio.run(_call(session, "send_message", {}))
    session.call_tool.assert_not_called()


def test_search_and_read_only_eligible_messages():
    now = datetime.now(timezone.utc).isoformat()
    valid = {"id": "one", "labelIds": ["INBOX"], "date": now}
    archived = {"id": "two", "labelIds": [], "date": now}
    draft = {"id": "three", "labelIds": ["INBOX", "DRAFT"], "date": now}
    results = [
        {"threads": [{"id": "thread"}]},
        {"messages": [valid, valid, archived, draft]},
        {**valid, "plaintextBody": "Synthetic message"},
    ]
    session = SimpleNamespace(call_tool=AsyncMock(side_effect=[
        CallToolResult(content=[], is_error=False, structured_content=data) for data in results
    ]))
    messages = asyncio.run(read_recent(session))
    assert len(messages) == 1
    assert messages[0]["id"] == "one"
    assert [call.args[0] for call in session.call_tool.call_args_list] == [
        "search_threads", "get_thread", "get_message"
    ]


def test_empty_search():
    session = SimpleNamespace(call_tool=AsyncMock(return_value=CallToolResult(content=[], is_error=False, structured_content={})))
    assert asyncio.run(read_recent(session)) == []


def test_json_wire_response_uses_sdk_field_names():
    result = CallToolResult.model_validate({
        "content": [{"type": "text", "text": "{}"}], "isError": False,
        "structuredContent": {},
    })
    session = SimpleNamespace(call_tool=AsyncMock(return_value=result))
    assert asyncio.run(_call(session, "search_threads", {})) == {}


def test_provider_error_is_classified_without_leaking_text():
    result = CallToolResult(
        content=[TextContent(type="text", text="invalid token: PRIVATE_DETAIL")],
        is_error=True,
    )
    session = SimpleNamespace(call_tool=AsyncMock(return_value=result))
    with pytest.raises(AccountError, match="invalid token") as exc:
        asyncio.run(_call(session, "search_threads", {}))
    assert "PRIVATE_DETAIL" not in str(exc.value)
