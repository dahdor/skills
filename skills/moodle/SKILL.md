---
name: moodle
description: "Work with a Moodle LMS through its REST API: courses, content, assignments, grades, deadlines, announcements, forums, dashboards, submissions, and resource downloads. Use when the user asks about their Moodle site, courses, assignments, grades, deadlines, course files, or course forums."
---

# Moodle

Moodle exposes its data through a web service REST API. This skill ships a self-contained Python CLI that calls it and returns JSON: courses, content, assignments, grades, deadlines, announcements, forums, dashboards, file submission, and resource download.

The CLI is `scripts/moodle_cli.py`, next to this file. Run the commands from the skill directory.

Adapted from [loyaniu/moodle-mcp](https://github.com/loyaniu/moodle-mcp), with techniques from Moodle-DL.

## Setup

Set two environment variables:

| Variable | Value |
|---|---|
| `MOODLE_URL` | `https://<site>/webservice/rest/server.php` |
| `MOODLE_TOKEN` | A web service token for that site |

The site issues a token at `<site>/user/managetoken.php`; `login/token.php` also issues one from a username and password. The token needs the functions the CLI calls enabled for its user.

The CLI reads the variables from the environment or from a `.env` file in the working directory; values already in the environment win. Never write the token into a repository, a script, or a command that is logged.

The CLI needs `requests`. When the system Python lacks it, run it in an ephemeral environment:

```bash
uv run --with requests python scripts/moodle_cli.py courses
```

## First commands

```bash
python scripts/moodle_cli.py courses
python scripts/moodle_cli.py deadlines
python scripts/moodle_cli.py dashboard
python scripts/moodle_cli.py daily
```

## Commands

### Courses and content

| Command | Description |
|---|---|
| `courses` | List every enrolled course |
| `content <course_id>` | Sections and modules of a course |
| `search <query>` | Search across all course materials |
| `announcements [course_id]` | Announcements from the course news forums |
| `activity [since_ts]` | Recent activity, last 7 days by default |
| `forum-list <course_id>` | Forums in a course, with intro and due or cutoff dates |
| `forum-discussions <forum_id> [page [perpage]]` | Discussion threads, 20 per page by default |
| `forum-read <discussion_id>` | Every post in a thread, with author, timestamp and attachments |

### Assignments and deadlines

| Command | Description |
|---|---|
| `assignments [course_ids...]` | Assignments, optionally filtered by course |
| `assignment-status <id>` | Submission and grading status of an assignment |
| `submit <assign_id> <file_path>` | Upload a file and submit it |
| `deadlines` | Upcoming deadlines sorted by due date |
| `overdue` | Unsubmitted assignments past their due date |
| `tasks` | Prioritized actionable tasks |

### Grades and progress

| Command | Description |
|---|---|
| `grades [course_id]` | Grade overview, or the detail of one course |
| `progress [course_id]` | Completion progress per course |
| `health <course_id>` | Progress, grades and overdue count for a course |

### Analysis and dashboards

| Command | Description |
|---|---|
| `analyze <assign_id>` | Assignment analysis |
| `requirements <assign_id>` | Structured requirements extracted from an assignment |
| `materials <assign_id>` | Course materials relevant to an assignment |
| `decompose <assign_id>` | Break an assignment into subtasks |
| `plan <assign_id>` | Step-by-step implementation plan |
| `dashboard` | Courses, deadlines and grades together |
| `daily` | Daily briefing: overdue, today's deadlines, grades |
| `weekly` | Weekly review: submitted, graded, deadlines, progress |
| `study-load` | Assignment distribution by week |
| `events` | Upcoming calendar events |
| `info` | Site information and the user's details |

Ignore the `ask` command: it routes keywords with a regular expression. Call the specific command the question needs and reason about the JSON.

## Submitting an assignment

The CLI delivers a file submission end to end over REST:

```bash
python scripts/moodle_cli.py submit <assign_id> <file_path>
```

It uploads the file to a fresh draft area (`webservice/upload.php`, `filearea=draft`), then calls `mod_assign_save_submission` with `plugindata[files_filemanager]=draft_id`. It refuses when a submission already exists, and passes `submissionstatement` when the assignment requires it (Moodle 4.1+). Verify afterwards with `assignment-status`, or by reading `lastattempt.submission.plugins[].fileareas[].files` from `mod_assign_get_submission_status`.

Pitfalls the command already handles:

- `upload.php` is a legacy endpoint: the auth parameter is `token`, not `wstoken`, and the response is a list of file objects; `data[0].itemid` is the draft id.
- The parameter names differ across Moodle core: `mod_assign_get_submission_status` takes `assignid` as a string, `mod_assign_save_submission` takes `assignmentid` as an int.
- `<assign_id>` is the assignment instance id from `assignments`, not the course module id in `mod/assign/view.php?id=`.

## Forums

Forums do not appear in `content` or `assignments`; use the dedicated commands:

```bash
python scripts/moodle_cli.py forum-list <course_id>
python scripts/moodle_cli.py forum-discussions <forum_id>
python scripts/moodle_cli.py forum-read <discussion_id>
```

- `intro_plain` and `message_plain` are the HTML-stripped versions of `intro` and `message`.
- `mod_forum_get_discussion_posts` (Moodle 3.7+) is used with a fallback to `mod_forum_get_forum_discussion_posts` on older sites.
- Creating discussions and posts is not supported. Use the site in a browser for that.

## Downloading resources

The REST API returns metadata for a file (name, size, URL), but `fileurl` points to `pluginfile.php`, which requires a session cookie. Appending the web service token as a query parameter authorizes the download without a browser:

```python
from urllib.parse import urlparse, parse_qsl, urlencode, urlunparse

def add_token_to_url(url: str, token: str) -> str:
    parts = list(urlparse(url))
    q = dict(parse_qsl(parts[4]))
    q["token"] = token
    parts[4] = urlencode(q)
    return urlunparse(parts)
```

Use it on `contents[].fileurl` from `content <course_id>`, and on `attachments[].url` (or `fileurl` on legacy responses) from forum posts. The full implementation, the module types it covers and its pitfalls are in [`references/moodle-resource-download.md`](references/moodle-resource-download.md).

`label` modules are the exception: their content is inline HTML on the course page, and the REST API does not expose it. Say so and ask the user to paste the text; do not guess what the rubric or instructions say.

## Two workflows

**A quick fact.** For "when is the exam" or "what does the rubric say", do not load the whole course. Search first, download the matching file and read only the relevant part, then check the news forum. If three or four targeted calls do not answer it, say what you checked and name the channel the institution actually uses for that fact. Do not fill the gap with web guesses. See [`references/quick-lookups.md`](references/quick-lookups.md).

**A deliverable.** Before writing anything the user will submit, read the macro context of the course: `content` for the structure, the program or schedule, the norms, and the rubric, then the module being answered. A module intro alone is not the evaluation contract, and a dated forum can carry the previous term's due date. If a rubric is a `label`, say you cannot read it and ask for it instead of inventing criteria.

## Optional: sync course files with Moodle-DL

Moodle-DL downloads every file of a course to a local folder. Run it in a directory holding its `config.json` and `moodle_state.db`:

```bash
uvx moodle-dl
```

`uvx` runs it ephemerally, so nothing is installed permanently. It downloads files only: grades, labels, forums and activities stay in the REST API. It does not delete local files the user added to the course folders.

## Troubleshooting

- **"MOODLE_URL not set"**: set the variables, or put them in a `.env` in the working directory.
- **"Invalid token"**: the token expired or was rotated. Generate one at `<site>/login/token.php` or `<site>/user/managetoken.php`.
- **Empty course list**: the token's user may lack `core_enrol_get_users_courses`. Check Site administration > Plugins > Web services > Manage tokens.
- **A fact is not in Moodle**: report what you checked, name the institution's real channel for it, and stop. Do not retry the same commands or search the web for institutional facts.

## References

| Subject | File |
|---|---|
| Fast path for factual questions | [`references/quick-lookups.md`](references/quick-lookups.md) |
| Token-authenticated file downloads | [`references/moodle-resource-download.md`](references/moodle-resource-download.md) |
| Endpoint map and adding CLI commands | [`references/moodle-rest-endpoints.md`](references/moodle-rest-endpoints.md) |
