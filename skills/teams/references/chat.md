# Surface — Teams Chat

Operating rules for 1:1 and group chats, independent of the browser tool or API driving Teams.

## Reading a conversation

- Verify the active conversation header matches the intended recipient's full name before quoting or replying.
- Read only the latest relevant window (typically the last 5–10 messages) with author, timestamp, body text, and attachment names; avoid dumping full chat DOM trees into context.
- Strip per-message UI chrome (translation prompts, hover action menus, hidden accessibility labels) when summarizing messages.

## Composing and sending

- **Paste multi-paragraph text instead of typing character by character.** In Teams chat composers, `Enter` sends immediately and long character-by-character typing frequently hits tool timeouts. Focus the composer and insert plain text via a synthetic clipboard paste (`ClipboardEvent("paste")` with `DataTransfer("text/plain")`) or native clipboard paste so `\n\n` paragraph breaks stay intact until you explicitly trigger Send.
- **Keep paste and send separate.** Insert text (and wait for any file attachment to finish uploading), re-verify the active conversation header and composer contents, then trigger Send.
- **Verify delivery after sending.** Wait briefly for the sent turn to render, then read back the last messages in the conversation pane and confirm your message text and any attachment card appear there.

## Watching a conversation for replies

- **Separate watch and send contexts.** Keep a long-running watcher on its own dedicated tab or connection, separate from any tab used to compose, navigate, or switch chats. Tearing down a watcher to send a message risks dropping replies or forgetting to re-arm it.
- **Watch via a compact change fingerprint.** Poll a minimal tuple (active header, message count, last author, last message prefix) rather than re-reading full message lists on every tick so context stays flat.
- **Account for background throttling.** Browsers throttle timers inside backgrounded or occluded tabs; keep polling intervals modest (a few seconds) and do not assume sub-second precision.
- **Ignore your own outbound messages.** Filter notifications on author or compare against the last confirmed outbound text so sending a reply does not re-trigger the watcher.
