import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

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
        SimpleNamespace(isError=False, structuredContent=data) for data in results
    ]))
    messages = asyncio.run(read_recent(session))
    assert len(messages) == 1
    assert messages[0]["id"] == "one"
    assert [call.args[0] for call in session.call_tool.call_args_list] == [
        "search_threads", "get_thread", "get_message"
    ]


def test_empty_search():
    session = SimpleNamespace(call_tool=AsyncMock(return_value=SimpleNamespace(
        isError=False, structuredContent={}
    )))
    assert asyncio.run(read_recent(session)) == []
