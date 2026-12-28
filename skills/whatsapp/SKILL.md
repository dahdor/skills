---
name: whatsapp
description: "WhatsApp: read or send chat messages, capture shared images or voice notes, and navigate chats or groups. Use whenever working in WhatsApp."
---

# WhatsApp

This file defines the operating contract for WhatsApp independent of how the agent reaches it (browser tool, desktop automation, or bridge). Load the transport references for your environment before acting.

## References

- [`references/web.md`](references/web.md): WhatsApp Web (`web.whatsapp.com`) anatomy, cold-sync readiness, virtualized message history, media images, voice notes, and DOM quirks for any browser tool.
- [`references/web-browse.md`](references/web-browse.md): `browse`-specific tab reuse, reusable [`scripts/read_chat.js`](scripts/read_chat.js) reader and [`scripts/send_message.js`](scripts/send_message.js) sender, binary image and voice-note capture, and multi-line composition (load only when driving WhatsApp Web with `browse`).

## Session

Linked-device login belongs to the operator. Open WhatsApp Web and ask the operator to scan the QR code when the login canvas appears; keep session data out of agent commands and files, and leave the session linked unless asked to log out.

## Operating invariants

1. **Verify the exact chat header before every write.** Confirm the active conversation title matches the intended contact or group before composing or sending; similar first names and group titles collide frequently.
2. **Treat writes as one-way doors.** Reading chats, scrolling history, and capturing received media are read-only. Sending a message, uploading media, reacting, forwarding, or deleting requires operator confirmation unless the operator explicitly pre-authorized direct replies for that chat.
3. **Read recent context first.** Inspect the latest messages in the target chat before drafting a reply so you match language, register, and thread context.
4. **Verify delivery in history.** A send action is done only after the outbound message appears in the conversation stream with a sent or delivered indicator, never from triggering Send alone.
5. **Defer voice and contact rules to the workspace.** Follow whatever contact directory and writing-style rules the operator's workspace defines rather than inventing defaults here.

## Unexplored

Sending attachments or voice notes, quoted replies, reactions, group administration, Status/Channels, and live chat watchers. Document each surface in its own `references/<surface>.md` and link it under References once exercised in earnest.
