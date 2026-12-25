# Transport Adapter — Outlook Web via `browse`

Load this file only when driving `outlook.cloud.microsoft` through `browse` (MCP or CLI). Read [`web.md`](web.md) alongside it for Outlook Web landmarks and quirks. Check `browse execute --help` for general `browse` globals (`page`, `snapshot`, `ref`, `files`, `state`).

## Persistent tab and MCP preference

Prefer the `browse` MCP tools (`status`, `tabs`, `execute`) when available so the relay lifecycle stays independent of shell commands. Open or reuse a named persistent tab to avoid reloading the SPA on every turn:

```bash
browse tabs new https://outlook.cloud.microsoft/mail/ --id outlook --keepOpen --keepVisible
```

Pass `--tab outlook` (or the `tab` ID returned by `browse` MCP) on subsequent `execute` calls. Close temporary tabs you opened without `--keepOpen` when finished.

## Extracting full email threads

Return long thread payloads directly (`return JSON.stringify(...)`) or write them via `files.write(name, text)` (`browse execute` omits Node `fs` and truncates `console.log` around 2 KB).

## Keyboard input and shell quoting

- **Use combo key presses and `insertText`:** send shortcuts with combo strings such as `keyboard.press("Control+Home")`, `keyboard.press("Control+A")`, and `keyboard.press("Shift+Enter")`, and insert paragraph text with `keyboard.insertText(text)` (`browse execute` does not support `keyboard.down("Shift")`).
- **Pass multi-line CLI scripts via stdin or `--file`:** pipe a single-quoted heredoc (`<<'EOF'` in bash/zsh, `@' ... '@` in PowerShell) to `browse execute --tab outlook --file -`, or pass `--file <script.js>` so shell quoting preserves quotes and CSS brackets.
