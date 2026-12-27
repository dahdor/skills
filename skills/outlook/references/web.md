# Transport — Outlook Web (`outlook.cloud.microsoft`)

Shared anatomy and UI quirks of Outlook Web (`outlook.cloud.microsoft/mail/`, redirected from `outlook.office.com/mail/`) for any browser tool (`browse`, Playwright, Chrome extensions, or DevTools). Outlook Web is a React SPA whose markup shifts over time; treat every selector below as a starting hint and fall back to live accessibility snapshots when an element is missing.

## Landmarks and selector hints

`aria-label` selectors below use English UI labels and localize to the account's display language.

- **Direct folder URLs:** navigate directly to `/mail/` (Inbox), `/mail/sentitems` (Sent Items), or `/mail/drafts` (Drafts) instead of hunting sidebar folder selectors.
- **Message list rows:** `[role="option"]` inside the message list listbox; each row's `aria-label` carries unread/draft status, sender, subject, timestamp, and preview text.
- **Reading and compose pane:** `#ReadingPaneContainerId` (or `[aria-label="Reading Pane"]`).
- **New mail button:** `button[aria-label="New mail"] >> nth=0` (Outlook Web's Ribbon split button renders two matching elements, breaking Playwright strict mode without `nth=0`).
- **Recipient boxes:** `[aria-label="To"][contenteditable="true"]` and `[aria-label="Cc"][contenteditable="true"]` inside the compose pane.
- **Subject box:** `input[aria-label*="subject" i]` (placeholder `"Add a subject"`).
- **Message body:** `[aria-label*="Message body" i][contenteditable="true"]` or `[role="textbox"][aria-multiline="true"]`.
- **Thread actions:** `button[aria-label="Reply"]`, `button[aria-label="Reply all"]`, and `button[aria-label="Forward"]` inside `#ReadingPaneContainerId`.
- **Inline draft actions:** `button[aria-label="Continue editing"]` and `button[aria-label="Discard"]` on an unsent `[Draft]` card inside a conversation.
- **Send button:** `button[aria-label="Send"]` inside `#ReadingPaneContainerId`.

## Known Outlook Web quirks

- **Add recipients one address at a time via typing + Enter.** Focus `To`, `Cc`, or `Bcc`, type one address, wait ~1 s for directory autocomplete, and press `Enter` to resolve it into a recipient pill before typing the next (`fill()` replaces the entire `contenteditable` field and wipes existing pills; typing two addresses without `Enter` concatenates them into `"No results found"`).
- **Resume inline drafts with "Continue editing".** Click `button[aria-label="Continue editing"]` inside `#ReadingPaneContainerId` to reopen an unsent reply or forward inside a thread (clicking the `[Draft]` label leaves the card collapsed).
- **Prepending notes to replies and forwards.** Focus the message body and press `Control+Home` before inserting text so the note lands above the quoted thread rather than at the end.
- **Reading long threads and links.** Check `#ReadingPaneContainerId` `innerText` length and expand collapsed history items when needed. Query `a[href]` inside the pane for links; mail security gateways (e.g., Microsoft Safe Links, Trend Micro URL rewriting) wrap outbound links in redirect URLs where the target sits in a query parameter (commonly `url=`).
- **Confirming delivery.** After clicking Send, wait 2–3 s and confirm `button[aria-label="Send"]` count drops to `0` and no `button[aria-label="Continue editing"]` / `[Draft]` remains in `#ReadingPaneContainerId`.
