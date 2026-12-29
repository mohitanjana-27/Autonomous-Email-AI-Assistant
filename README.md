# Autonomous Email AI Assistant

Local assistant that extracts reviewable tasks from a dedicated synthetic mailbox. See [ROADMAP.md](ROADMAP.md) and [PHASE0.md](PHASE0.md) for the project plan and safety boundaries.

## Current state

Project scaffolding and validated configuration are in place. Configuration checks the OAuth client file path, test account email, Gmail read-only scope, and approved Gmail MCP endpoint. OAuth sign-in, Gmail access, and Claude API calls are not implemented.

The `fixtures/inbox/` directory contains synthetic messages only. Do not use a real mailbox or add credentials to this repository.

## Local configuration

1. Copy `.env.example` to `.env`.
2. Set `GOOGLE_CLIENT_SECRET_FILE` to the absolute path of your OAuth client JSON file stored outside this repository.
3. Set `GOOGLE_ACCOUNT_EMAIL` to the dedicated synthetic test account.
4. Keep `GOOGLE_OAUTH_SCOPES` set to Gmail read-only and `GOOGLE_GMAIL_MCP_ENDPOINT` set to the example value.

The application rejects credentials stored inside the repository and rejects any additional OAuth scope or other endpoint. Keep `.env` and credential files private; `.env` is ignored by Git.

## Verify configuration tests

```bash
python3 -m pytest -q tests/unit/test_config.py
```
