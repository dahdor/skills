# Transport Adapter — WhatsApp Web via `browse`

Load this file only when driving `web.whatsapp.com` through `browse` (MCP or CLI). Read [`web.md`](web.md) alongside it for WhatsApp Web landmarks and quirks. Check `browse execute --help` for general `browse` globals (`page`, `snapshot`, `ref`, `files`, `state`).

## Persistent tab

Open or reuse the named persistent tab so later turns skip WhatsApp's multi-minute cold sync:

```bash
browse tabs new https://web.whatsapp.com --id whatsapp --keepOpen --keepVisible
```

Pass `--tab whatsapp` to subsequent `browse execute` calls and leave the tab open when done.

## Reusable reader script (`scripts/read_chat.js`)

Run [`scripts/read_chat.js`](../scripts/read_chat.js) (path resolved relative to the installed skill directory) against `--tab whatsapp`. Configure it through `state.req` (consumed once the tab is ready) or by prepending `const REQ = {...};` over stdin (`--file -`):

```bash
# List visible chats (and active chat header)
browse execute --tab whatsapp --file <skill-dir>/scripts/read_chat.js

# Read a specific chat with virtualized scroll-up and binary image capture
browse execute --tab whatsapp --code 'state.req = { chat: "Alice", scrolls: 6, images: true };'
browse execute --tab whatsapp --timeoutMs 180000 --file <skill-dir>/scripts/read_chat.js
```

Options supported on `state.req` / `REQ`:

- `chat` (`string`, optional): chat title to open (exact match preferred, then case-insensitive substring; falls back to sidebar search when off-screen). Omit to list visible sidebar chats.
- `scrolls` (`number`, default `6`): upward scroll steps inside `#main` to collect virtualized history (`0` reads only currently mounted rows).
- `images` (`boolean`, default `false`): capture visible message photos in `#main` as real binary PNG files inside `files.dir` and return their paths in `savedImages`.
- `maxImages` (`number`, default `8`): cap on images captured per run so photo-heavy chats finish predictably; raise alongside `--timeoutMs` when capturing more.
- `imagePrefix` (`string`, default `"wa_img"`): filename prefix inside `files.dir` (pass a distinct prefix if keeping captures from multiple runs).
- `waitSec` (`number`, default `45`): seconds to wait for `#pane-side` on a cold tab before returning `status: "loading"` or `"qr_required"`. Pass `--timeoutMs` larger than `waitSec * 1000` (for example, `--timeoutMs 240000` with `waitSec: 200`) when waiting through a cold sync in one call; otherwise retry while `status === "loading"`.

## Reusable sender script (`scripts/send_message.js`)

Run [`scripts/send_message.js`](../scripts/send_message.js) against `--tab whatsapp` after operator confirmation. Configure it through `state.req = { chat, text, waitSec? }` or by prepending `const REQ = {...};` over stdin (`--file -`):

```bash
browse execute --tab whatsapp --code 'state.req = { chat: "Alice", text: "First paragraph.\n\nSecond paragraph." };'
browse execute --tab whatsapp --timeoutMs 90000 --file <skill-dir>/scripts/send_message.js
```

The script waits for `#pane-side`, opens the target chat if needed, aborts with `status: "aborted_wrong_header"` unless `#main header` matches (preserving `<img alt>` emoji and normalizing `\uFE0F`), composes `\n` and `\n\n` breaks with `Shift+Enter`, sends with `Enter`, and polls `#main` for a confirmed delivery indicator before returning `status: "sent"`.

## Binary image capture

Capture WhatsApp photos with Playwright `locator.screenshot({ path: files.path(...) })` (as `scripts/read_chat.js` does). `browse`'s `files.write(name, data)` accepts only UTF-8 text and ignores encoding arguments, while `page.evaluate` caps returned string lengths; `locator.screenshot()` writes valid binary PNGs directly to `files.dir` with zero base64 inflation. Delete temporary captured images once you finish inspecting them.

## Voice-note extraction

Fetch the decrypted OGG payload (see [`web.md`](web.md)), base64-encode it inside `page.evaluate` (returning in slices for long recordings to stay under `page.evaluate` return limits), write the base64 text with `files.write(...)`, decode to `.ogg` locally for direct audio inspection, and delete the temporary files once done.

## Composing multi-line messages

Prefer [`scripts/send_message.js`](../scripts/send_message.js) for standard text sends. When composing manually, insert line breaks with `keyboard.press("Shift+Enter")` and text with `keyboard.insertText(line)` before pressing `Enter` (`browse execute` does not support `keyboard.down("Shift")`).

Always press `Shift+Enter` twice unconditionally for a blank line between paragraphs — never inspect `composer.innerText` to decide whether a blank line was inserted (WhatsApp Web's Lexical composer reports `\n\n` in `innerText` for a single line break and `\n\n\n\n` for a blank line).
