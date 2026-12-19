---
name: teams
description: "Microsoft Teams: read or send chat messages, watch a conversation for replies, upload or download shared files, and navigate chats or channels. Use whenever working in Microsoft Teams."
---

# Microsoft Teams

This file defines the operating contract for Microsoft Teams independent of how the agent reaches it (browser tool, desktop automation, or API). Load the surface reference for what you are doing and the transport reference for the tool driving Teams before acting.

## References

Surfaces (what you are operating on):

- [`references/chat.md`](references/chat.md): reading history, composing and pasting multi-paragraph messages, verifying delivery, and watching a chat for replies.
- [`references/files.md`](references/files.md): uploading attachments and downloading shared or forwarded files.

Transports (how this environment drives Teams):

- [`references/web.md`](references/web.md): Teams Web (`teams.cloud.microsoft`) anatomy, landmark hints, and idle-tab quirks for any browser tool.
- [`references/web-browse.md`](references/web-browse.md): `browse`-specific constraints and watch/upload patterns (load only when driving Teams with `browse`).

If your environment uses another browser tool or API with no transport reference yet, work from the surface files and `references/web.md` (when on web), and add a transport reference once patterns stabilize.

## Session

Login is the operator's. Open Teams and ask the operator to sign in when a login or MFA prompt appears; keep credentials out of agent commands and files, and leave the session signed in unless asked to sign out.

## Operating invariants

1. **Verify the exact recipient before every write.** Confirm the active conversation header matches the intended full name or channel before composing, uploading, or sending. Similar names (e.g., spelling variants of a first name) are common in large directories; disambiguate by full name before acting.
2. **Treat writes as one-way doors.** Reading messages, checking unread chats, downloading files, and watching a conversation are read-only. Sending a message, uploading a file, editing, or deleting requires operator confirmation unless the operator explicitly pre-authorized direct replies for that conversation.
3. **Read recent context first.** Inspect the latest messages in the target conversation before replying so you mirror language, register, and thread context.
4. **Verify delivery in history.** A send action is done only after the sent message or attachment card appears in the conversation history (never from clicking the send button alone).
5. **Defer voice and contact rules to the workspace.** Follow whatever contact directory and writing-style rules the operator's workspace defines rather than inventing defaults here.

## Unexplored

Teams & Channels threaded posts, Activity feed, global Search, Calendar and meetings, Calls and transcripts, Reactions, and Message edits/deletions. When one of these surfaces is used in earnest, document its behavior in its own `references/<surface>.md` and link it under Surfaces above.
