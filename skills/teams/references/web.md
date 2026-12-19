# Transport — Teams Web (`teams.cloud.microsoft`)

Shared anatomy and UI quirks of the Microsoft Teams Web SPA for any browser tool (`browse`, Playwright, Chrome extensions, or DevTools). Teams Web is a living React/Fluent application whose markup ships frequently; treat every selector below as a starting hint and prefer live accessibility snapshots (`snapshot` / `role` / `aria-label`) when an element is missing.

## Landmarks and selector hints

- **Active conversation header:** `[data-tid="chat-title"]`, falling back to the chat header `h2` or `[role="heading"]`.
- **Chat list sidebar:** `[role="treeitem"]` or `[data-tid="chat-list-item"]` entries. Match by full display name when switching chats, and watch for transient popovers (such as `[data-tid="waffle-popover"]`) intercepting clicks on sidebar rows.
- **Conversation tabs:** `[role="tab"]` inside the chat header (`Chat`, `Shared` / `Files`, etc.).
- **Message stream:** `[data-tid="chat-pane-message"]` inside `[data-tid="chat-pane-item"]` (author commonly in `[data-tid="message-author-name"]`). Message rows also contain noise buttons (`[data-tid="message-actions-menu-hidden-button"]`, `[data-tid="translate-suggestion-button"]`); exclude them when listing interactive controls.
- **Composer editor:** `[data-tid="ckeditor"] [contenteditable="true"]` or `[role="textbox"][contenteditable="true"]`.
- **Compose action bar:** `[data-tid="sendMessageCommands-send"]` / `[data-tid="newMessageCommands-send"]` / `button[aria-label="Send"]`, and `[data-tid="sendMessageCommands-FilePicker"]` (attach paperclip). Note that Teams switches the `data-tid` prefix between `sendMessageCommands-*` and `newMessageCommands-*` when formatting options are expanded vs. collapsed.
- **Attachment area in composer:** `[data-tid="file-attachments-container"]` or attachment elements scoped to the composer footer (`[data-tid="message-pane-footer"]` or the ancestor container of `[data-tid="ckeditor"]`), plus `[role="progressbar"]` / `[data-tid*="upload-progress"]` while an upload is in flight.

## Known Teams Web quirks

- **Idle-tab toolbar unmount:** when a Teams Web tab sits idle or backgrounded, Teams can unmount the attach button (`FilePicker`) and other compose extensions until the compose area wakes up. If the attach button is missing while the composer is visible, click/focus the editor or toggle `Show Formatting options` (`expand-compose`) once and re-query before assuming attachment upload is unavailable.
- **Localization:** `aria-label` and menu text follow the user's Teams display language (for example, `"Upload from this device"` vs. `"Cargar desde este dispositivo"`, `"Send"` vs. `"Enviar"`). Prefer `data-tid` or check both English and the operator's UI language when matching visible labels.
- **Pasting plain text:** synthetic `ClipboardEvent("paste")` with a `DataTransfer` carrying `text/plain` works reliably on Teams' CKEditor composer and preserves blank lines between paragraphs; allow ~500–800 ms after dispatching paste for editor state to enable the Send button.
