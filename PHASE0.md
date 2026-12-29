# Phase 0 setup record

## Decisions

- Use a dedicated personal Gmail test account with two-step verification and synthetic email only. The owner reported that the account and test Inbox are ready. The mailbox has not been inspected by the app.
- Use Google Workspace Gmail MCP for access. The first sync will cover the previous seven days. Poll every five minutes, search the Inbox, overlap searches, deduplicate by Gmail message ID, and reconcile after gaps. Exclude spam, trash, and drafts. Search coverage and behavior need a live test in Phase 1.
- Request only `https://www.googleapis.com/auth/gmail.readonly` for Gmail reading. Calendar, Gmail writes, and real-account access require later approval.
- Keep Claude API access off until its later phase. Review provider terms, budget, and the specific synthetic content sent before enabling it.

## Google setup

- Google Cloud project: `email-assistant-test`.
- Gmail API and Gmail MCP API are enabled.
- Google Auth Platform is configured for an external app in Testing. The dedicated account was added as a test user and the Gmail read-only scope was selected.
- A desktop OAuth client was created with **Use this client for an AI-powered agent** enabled. Its downloaded JSON is stored outside the public repo at `~/.config/email-assistant/client_secret.json` with owner-only permissions. The client file's presence and file permissions were checked without opening it.
- The selected Gmail API quota rows showed 1,200,000 units per minute per project and 6,000 units per minute per user. These are quota units, with a cost that varies by method. The separate **Previous quota** rows were excluded.

The app has not completed OAuth sign-in or called Gmail MCP yet. Phase 1 will verify the granted scope, connected account, and MCP search and read behavior. [Google Workspace MCP tools](https://developers.google.com/workspace/guides/mcp-server-tools), [Google quota guidance](https://developers.google.com/workspace/gmail/api/guides/quotas).

## Security and local files

- Treat every message and header as untrusted data. Synthetic `.eml` fixtures use the reserved `example.invalid` domain and cannot deliver mail.
- Keep credentials, tokens, actual account settings, database files, and real email outside the public repository. Keep the local data directory owner-only.
- Verify the connected mailbox against the configured test account before reading mail. Request only the approved scope.
- The repo contains a placeholder `.env.example`, local setup notes, and the roadmap. No Google or Claude provider code was needed for Phase 0.

Phase 1 will pin its Google MCP dependencies, build the local sign-in and read command, and check the synthetic mailbox only after a separate go-ahead.
