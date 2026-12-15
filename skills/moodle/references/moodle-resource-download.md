# Downloading Moodle Resources: Token-Authenticated pluginfile.php

## The pattern

The REST API returns metadata for files (filename, size, `fileurl`) but the `fileurl` points to `pluginfile.php`, which 401s without a session cookie. The token-auth trick is the single most useful piece of Moodle plumbing: appending `?token=YOUR_WSTOKEN` to the URL authorizes the download with the web service token alone.

**Adapted from Moodle-DL** (`moodle_dl/downloader/task.py`, `add_token_to_url`). Moodle-DL is the reference implementation for this: when something in this domain is non-obvious, check there first.

## Implementation

```python
from urllib.parse import urlparse, parse_qsl, urlencode, urlunparse
import os
import requests

def add_token_to_url(url: str, token: str) -> str:
    parts = list(urlparse(url))
    q = dict(parse_qsl(parts[4]))
    q["token"] = token
    parts[4] = urlencode(q)
    return urlunparse(parts)

def download_resource(fileurl: str, dest_path: str, token: str | None = None) -> int:
    """Download a Moodle file with token auth. Returns bytes written."""
    tok = token or os.environ["MOODLE_TOKEN"]
    authed = add_token_to_url(fileurl, tok)
    resp = requests.get(authed, allow_redirects=True, timeout=30)
    resp.raise_for_status()
    with open(dest_path, "wb") as f:
        f.write(resp.content)
    return len(resp.content)
```

## How to find the URLs

The `contents[].fileurl` field from `core_course_get_contents` (returned by `moodle_cli.py content <course_id>`) is the canonical source. For forum posts, `attachments[].url` (Moodle 3.7+) or `attachments[].fileurl` (legacy) works the same way.

## What works, what doesn't

| Module type              | Has fileurl? | Token auth works? | Notes                                    |
|--------------------------|--------------|-------------------|------------------------------------------|
| `resource` (PDF, DOCX)   | ✅           | ✅                | Most common case                         |
| `folder`                 | ✅ (per file)| ✅                | Iterate contents[].fileurl               |
| `forum` post attachments | ✅           | ✅                | `post.attachments[].url`                 |
| `assign` submissions     | ✅           | ✅                | `mod_assign_get_submissions`             |
| `page` (HTML in Moodle)  | ❌           | n/a               | Content is in `intro`, not a file        |
| `url` (external link)    | ❌           | n/a               | It's an external URL                     |
| `label` (inline HTML)    | ❌           | n/a               | **API doesn't expose this at all**       |
| `quiz` questions/media   | partial      | ✅                | `mod_quiz_get_attempt_data`              |

### The `label` problem

`label` modules (rubrics, custom instructions, anything teachers write inline on the course page) are **not** downloadable via the REST API. The `core_course_get_module` endpoint returns no body for them, and `mod_label_*` endpoints don't exist in the standard API. Only options:

1. Open the course page in a logged-in browser (out of scope for an automated pipeline)
2. Ask the user to copy-paste the content
3. Skip it and explicitly tell the user "I can't see this part"

Don't burn time trying `core_course_get_module` or `mod_label_*` — they don't return what you need.

## Reading the downloaded files

MIME-type matters. Don't try to read a PDF as text — use `pymupdf` or `marker-pdf`.

| File type  | Tool                                        | Install                                                       |
|------------|---------------------------------------------|---------------------------------------------------------------|
| PDF (text) | `pymupdf` (`page.get_text()`)               | `uv pip install pymupdf`                                      |
| PDF (scan) | `marker-pdf`                                | heavy (~5GB models) — try `pymupdf` first                     |
| DOCX       | `python-docx` (`Document(path).paragraphs`) | `uv pip install python-docx`                                  |
| PPTX       | `python-pptx`                               | `uv run --with python-pptx`                                   |
| XLSX       | `openpyxl` or `pandas.read_excel()`         | standard                                                      |

### Tooling

Do not install these into the system Python. Run the script in an ephemeral environment, or let `uv run --with <package>` provide the interpreter and the dependency together:

```bash
uv run --with pymupdf --with python-docx python script.py
```

## Common pitfalls

1. **Forgetting `?forcedownload=1`**: Some `fileurl` values are `view.php`-style preview URLs and don't include `forcedownload`. Add it yourself before the token if you want a direct download rather than a preview HTML page.

2. **Double-encoding URLs**: `fileurl` values from the API sometimes have `%XX` sequences already encoded. If you pass them through `urlencode` twice, you get `%2525` and the file 404s. The `add_token_to_url` implementation above uses `urlencode(q)` (not `quote_plus`) which is correct because `q` is the parsed query dict, not the original raw string.

3. **Content-Disposition vs raw bytes**: `pluginfile.php` with `?forcedownload=1` returns the raw file with a `Content-Disposition: attachment; filename=...` header. With `requests`, `resp.content` is the bytes — write them directly to disk. Don't try to parse the filename from the header unless you actually need it (the API already gave you the filename in the `contents[].filename` field).

4. **Token leaks in logs**: The `add_token_to_url` result contains the token in the query string. If you log the URL anywhere (debug, error messages, `print()`), the token leaks. When debugging, log the URL *without* the token and add it back only at request time.

5. **Per-token rate limits**: Some Moodle instances throttle web service calls. Bulk-downloading a whole course's worth of PDFs in a tight loop can trigger `errorcode: "invalidtoken"` or `errorcode: "accessexception"` after a few hundred requests. Add a small `time.sleep(0.1)` between downloads if you're hitting a course with hundreds of files.
