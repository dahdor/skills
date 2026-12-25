---
name: outlook
description: "Outlook: read email threads, search mail, stage or resume drafts, reply, forward, and send messages. Use whenever working in Outlook."
---

# Outlook

This file defines the operating contract for Outlook independent of how the agent reaches it (browser tool, desktop automation, or API). Load the transport references for your environment before acting.

## References

- [`references/web.md`](references/web.md): Outlook Web (`outlook.cloud.microsoft`, `outlook.office.com`) anatomy, recipient pill resolution, resuming inline drafts, and DOM quirks for any browser tool.
- [`references/web-browse.md`](references/web-browse.md): `browse`-specific tab reuse, full-thread extraction past console limits, and keyboard/quoting patterns (load only when driving Outlook Web with `browse`).

## Session

Login and MFA belong to the operator. Open Outlook and ask the operator to sign in when a login or MFA prompt appears; keep credentials out of agent commands and files, and leave the session signed in unless asked to sign out.

## Operating invariants

1. **Verify recipients, subject, and body before every send.** Confirm every intended address resolved in `To`, `Cc`, and `Bcc`—along with subject and body—before triggering Send.
2. **Treat sends, replies, forwards, and deletes as one-way doors.** Reading mail, inspecting links, and staging a draft are reversible. Sending, replying, forwarding, or deleting requires operator confirmation unless the operator explicitly pre-authorized it.
3. **Inspect Sent Items and Drafts before retrying an interrupted send.** If a send call disconnects mid-flight, check Sent Items and open drafts first so you never double-send.
4. **Verify delivery after sending.** Confirm the message leaves the composer with no remaining unsent draft (or appears in Sent Items) before reporting delivery.
5. **Defer voice and contact rules to the workspace.** Follow whatever contact directory and writing-style rules the operator's workspace defines rather than inventing defaults here.

## Unexplored

Calendar and meeting invites, attachments upload and download, Contacts/People, inbox rules and categories, S/MIME, and Microsoft Graph API transport. Document each surface in its own `references/<surface>.md` and link it under References once exercised in earnest.
