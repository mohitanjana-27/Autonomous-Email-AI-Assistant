# Autonomous Email AI Assistant

Local assistant that extracts reviewable tasks from a dedicated synthetic mailbox. See [ROADMAP.md](ROADMAP.md) and [PHASE0.md](PHASE0.md) for the project plan and safety boundaries.

## Current state

Project scaffolding and validated configuration are in place. Configuration checks the OAuth client file path, test account email, Gmail read-only scope, and approved Gmail MCP endpoint. OAuth sign-in and Gmail MCP reads work with the dedicated test account. Claude API calls are not implemented.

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

## Connect the synthetic Gmail mailbox

With the virtual environment active, run:

```bash
python -m app.cli connect
python -m app.cli status
python -m app.cli status --refresh
python -m app.cli read --limit 5
python -m app.cli read --limit 5 --show-excerpts
python -m app.cli disconnect
python -m app.cli audit
```

Connect opens Google's consent screen and requests Gmail read-only access.
Select the dedicated synthetic account. Tokens are encrypted locally using a
key in macOS Keychain and stored outside the repository, beside the OAuth client
file. Status rechecks identity and refreshes the token when needed. Reconnect
if authorization expires or is revoked. Transient refresh failures can be
retried without a new sign-in. Use `status --refresh` to exercise a refresh
before the access token expires. Disconnect blocks subsequent reads immediately
and revokes the grant before removing the local token; if revocation fails,
retry the disconnect. If Google still rejects revocation, review the grant in
Google Account connections. Only after confirming that access has been revoked
in Google Account, use `python -m app.cli disconnect --confirm-revoked` to clear
the pending disconnect and local token. A pending disconnect blocks reconnect
and reading until revocation succeeds or is explicitly confirmed by the owner.

The private `connection-audit.jsonl` file is stored in the same owner-only
directory as the credentials, outside Git. It records timestamps, attempt IDs,
operation, outcome and duration for CLI connection verification, refresh,
disconnect and bounded read operations. No credentials, account addresses or
email contents are recorded. Run `python -m app.cli audit` to view recent
entries. This is an operation-level audit; per-request SDK/network auditing and
long-term retention will be implemented when the persistent worker is added.
The read command uses an allowlist of three Gmail MCP read tools and searches
the last seven days of the Inbox. The default output is a count; excerpts
require an explicit flag. The bounded demo is not a complete sync.

Gmail MCP does not currently publish an account-profile tool. Until February 1,
2027, the CLI uses the Gmail REST profile endpoint solely to validate the
authenticated email address with the existing read-only scope. Message access
is exclusively via MCP. The identity check fails closed from that date until
the permitted identity verification route is reviewed.

Run all mocked tests with `python -m pytest -q`.
