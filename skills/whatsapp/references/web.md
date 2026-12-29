# Transport — WhatsApp Web (`web.whatsapp.com`)

Shared anatomy and UI quirks of WhatsApp Web for any browser tool (`browse`, Playwright, Chrome extensions, or DevTools). WhatsApp Web is a React SPA whose markup shifts over time; treat every selector below as a starting hint and fall back to live accessibility snapshots when an element is missing.

## Readiness and cold sync

- **Wait for `#pane-side`, never body text length.** A fresh tab downloads and decrypts chat history for 1–4 minutes behind a loading screen (`"Loading your chats"` / `"Your messages are downloading"`). Treat the session as ready only when `#pane-side` mounts, or logged out when the QR login `canvas` renders without `#pane-side`.
- **Keep one tab alive across turns.** Closing and reopening `web.whatsapp.com` forces another full sync. Reuse a single persistent tab whenever the browser tool supports it.

## Landmarks and selector hints

- **Sidebar chat list:** `#pane-side`, with chat rows in `[role="listitem"]` or `[role="row"]`; the first `span[title]` in each row is the chat title (later `span[title]` nodes carry last-message previews).
- **Sidebar search box:** `input[role="textbox"]` (or `input[type="text"]` / `input[type="search"]`, formerly `[contenteditable="true"][role="textbox"]`) inside `#side` (commonly `[data-tab="3"]`); read text via `el.value || el.innerText` so both `<input>` and `contenteditable` builds work.
- **Active chat header:** `#main header`, with the chat or group title in `span[title]` or `span[dir="auto"]`. Emoji in contact or group names render as `<img alt="…">` and vanish from `innerText`, so check `img[alt]` alongside text when disambiguating contacts that share a prefix.
- **Virtualized message stream:** the scrollable `div` inside `#main` with `overflow-y: auto | scroll` and `scrollHeight > clientHeight`. Messages live in `[data-id]` elements (`[role="row"]`), marked `.message-in` (incoming) or `.message-out` (outgoing; outbound rows also carry `[data-icon="tail-out"]` or a `true_` `data-id` prefix), with `[data-pre-plain-text]` carrying `"[time, date] Sender: "` and visible text in `span.selectable-text`.
- **Composer and Send:** `#main footer [contenteditable="true"][role="textbox"]`, with Send button `[data-icon="send"]` / `button[aria-label="Send"]` (localized to the UI language).
- **Delivery indicators:** outbound rows show `[data-icon="msg-time"]` while pending, `[data-icon="msg-check"]` when sent to the server, and `[data-icon="msg-dblcheck"]` when delivered or read; when those icon attributes are absent, check `[aria-label]` values (`" Sent "`, `" Delivered "`, `" Read "`, localized to the UI language).
- **Media images:** received photos render as `img[src^="blob:https://web.whatsapp.com/"]` with `naturalWidth >= 150`.
- **Voice notes:** received audios render inside `[data-id]` rows with a play control (`[data-icon="audio-play"]` or `[aria-label*="Play voice"]`, localized to the UI language).

## Known WhatsApp Web quirks

- **Click chats with real browser input, not DOM `el.click()`.** Calling `el.click()` inside `page.evaluate` frequently fails to trigger WhatsApp's React selection handler, leaving `#main` closed. Use Playwright locator clicks (`locator.click()`) on the matched row's chat-title `span[title]` or select via the sidebar search box.
- **Virtualized history requires incremental scrolling.** `#main` unmounts older rows outside the viewport. Start at the bottom and step upward through the scroll container, deduplicating by `[data-id]` and anchoring newly discovered rows against overlapping seen IDs to preserve chronological order.
- **Duplicate image elements per photo.** WhatsApp often mounts both a blurred preview and the full `<img>` with the same `blob:` URL. Deduplicate by `src`, verify `naturalWidth >= 150` and rendered size `>= 120×80` px, and target the validated full-size `<img>` node rather than the first matching `src`.
- **Dismissing sidebar search:** click the search box's back/clear button (or clear the input text) rather than pressing `Escape`, which closes `#main`.
- **Extract voice notes by `filehash`, never by cache order.** Entries in `caches.open("lru-media-array-buffer-cache")` are not chronologically ordered, and WhatsApp's built-in transcription is unreliable. Resolve the target row's `[data-id]` in IndexedDB `model-storage` → `message` (walking the `rowId` or `t` index with cursor `"prev"`), read `filehash` (or `encFilehash`), and match its `encodeURIComponent(...)` key in `lru-media-array-buffer-cache` (verify `OggS` magic bytes; if absent, briefly click Play and Pause on that row to populate the cache) before decoding and listening to the `.ogg` directly.
- **Composing multi-line messages:** pressing plain `Enter` sends immediately. Use `Shift+Enter` for line breaks, or synthetic clipboard paste (`ClipboardEvent("paste")` with `DataTransfer("text/plain")`); note that WhatsApp Web's Lexical composer doubles `\n\n` on paste into extra blank lines, so prefer `Shift+Enter` when exact single blank lines matter.
