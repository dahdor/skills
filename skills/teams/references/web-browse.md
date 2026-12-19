# Transport Adapter — Teams Web via `browse`

Load this file only when driving `teams.cloud.microsoft` through the `browse` CLI (`browse execute`). Read [`web.md`](web.md) alongside it for Teams Web landmarks and quirks. Check `browse execute --help` for general `browse` globals (`page`, `snapshot`, `ref`, `files`, `state`); this file covers only the Teams-specific delta.

## File uploads and screenshots

- **Attach via `setInputFiles` on the menu item, not `filechooser`.** `browse` does not support `page.waitForEvent("filechooser")`. Click the attach button (`[data-tid="sendMessageCommands-FilePicker"]`), locate the `"Upload from this device"` / `"Cargar desde este dispositivo"` `[role="menuitem"]`, and call `locator.setInputFiles(path)` directly on it.
- **Respect `browse` file roots and size cap.** `browse` restricts uploads and screenshot paths to its configured file roots (`files.roots`, typically the OS temp directory — `%LOCALAPPDATA%\Temp` on Windows) and caps uploads at `50 MB` per call. Copy files into that temp directory before calling `setInputFiles`, delete the staged copy in a `finally` block right after sending, and use `return await page.screenshot()` (or write inside `files.dir`) when capturing diagnostics. For archives larger than `50 MB`, deliver via a shared drive or OneDrive link instead of `browse` upload.

## Tab locking and watching a chat

- **One `execute` per tab at a time.** `browse execute` serializes calls on the same tab; a background watcher (`--timeoutMs 0`) holds the tab until it exits. Open a **second Teams tab** dedicated to watching (or only watch on tab A while sending/browsing on tab B) so outbound messages never require killing and re-arming the watcher.
- **Minimal watch pattern:** pass `--timeoutMs 0` on the watch tab, poll a lightweight fingerprint every ~3–5 s inside `page.evaluate(...)`, and return as soon as the latest incoming message changes (ignoring the operator's own author name):

```js
// Adapt selectors from live page if Teams markup drifts; run on a dedicated watch tab.
const last = () => page.evaluate(() => {
  const header = document.querySelector('[data-tid="chat-title"], h2, [role="heading"]')?.innerText?.trim() || "";
  const items = [...document.querySelectorAll('[data-tid="chat-pane-message"]')];
  const tail = items.at(-1);
  const author = tail?.closest('[data-tid="chat-pane-item"]')?.querySelector('[data-tid="message-author-name"]')?.innerText?.trim() || "";
  return { header, count: items.length, author, text: tail?.innerText?.trim().slice(0, 400) || "" };
});
const baseline = await last();
for (;;) {
  await page.waitForTimeout(4000);
  const cur = await last();
  if (cur.count !== baseline.count || cur.text !== baseline.text) return cur;
}
```

- **Avoid shell-quoting fragile JS inline.** For anything longer than a few lines, write the script to a temporary `.js` file and run `browse execute --tab <id> --file <script.js>` so PowerShell/bash quoting never corrupts selectors.
