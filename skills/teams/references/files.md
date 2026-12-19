# Surface — Teams Files & Attachments

Operating rules for uploading attachments in chat and downloading shared or forwarded files, independent of the browser tool or API driving Teams.

## Uploading attachments

- **Scope upload verification to the composer, never the whole page.** Checking `document.body` for the filename false-positives whenever an earlier message in the chat already mentioned or attached that filename.
- **Wait for all three completion signals before clicking Send:**
  1. No upload progress indicator is active inside the composer (`progressbar`, uploading status, or upload-progress element gone).
  2. The attachment chip naming the uploaded file is visible inside the composer attachment area.
  3. The Send button is enabled (`disabled === false` and `aria-disabled !== "true"`).
- **Large files and previews:** Teams uploads chat attachments through OneDrive. When sending an archive (e.g., `.zip`) alongside a document the recipient will want to view immediately (e.g., a `.pdf`), sending the standalone document makes in-Teams preview work in one click.
- **Verify the attachment card in history.** After clicking Send, confirm the file card renders inside the latest conversation message rather than only checking that the composer cleared.

## Downloading files

- **Use the chat's `Shared` tab for forwarded or stubborn file cards.** Forwarded message cards in the chat stream frequently lack a clean direct download trigger or nest controls inside opaque wrappers. Switch to the conversation's **`Shared`** (or `Files`) tab, locate the file by name, open or select it, and click **`Download`**.
- **Verify the download finished on disk.** Wait until the browser's temporary partial extension (such as `.crdownload` or `.part`) disappears and the final file exists with non-zero byte size before reading or passing it downstream.
- **Return to the `Chat` tab afterward** if the same tab will be used to read or reply to messages.
