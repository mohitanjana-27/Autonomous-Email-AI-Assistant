# Phase 0 decisions

- Test account: dedicated personal Gmail account with 2-Step Verification.
- Test data: synthetic emails only.
- Sync target: Inbox only, excluding spam, trash, and drafts. Do not require a label.
- Poll interval: five minutes.
- Initial backfill: seven days.
- Sync approach: Google Workspace Gmail MCP, using search with overlap, message-ID deduplication, and reconciliation.
- Phase 1 Google permission: Gmail read-only only.
- Calendar, Google write permissions, hosting, and real inbox access are out of scope until their approved phases.
- Gmail API quota shown in Cloud Console: 1,200,000 units per minute per project and 6,000 units per minute per user per project. The separate “Previous quota” rows are not the current limits.
- Project: `email-assistant-test`.
