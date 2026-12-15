# Moodle REST API — Endpoints Reference

Condensed knowledge bank for the `scripts/moodle_cli.py` command in this skill. Use this when **adding a new CLI command** for a Moodle module type (forums, quizzes, glossaries, wikis, etc.) or when **diagnosing why a known module doesn't appear** in an existing command.

## Module → Endpoint map (verified against production Moodle sites, 2026)

| Module type | List endpoint | Get contents endpoint | Get user-state endpoint |
|---|---|---|---|
| `forum` | `mod_forum_get_forums_by_courses` | `mod_forum_get_forum_discussions` + `mod_forum_get_discussion_posts` | n/a (just `core_enrol`) |
| `assign` | `mod_assign_get_assignments` | n/a (data is in the list) | `mod_assign_get_submission_status` |
| `quiz` | `mod_quiz_get_quizzes_by_courses` | `mod_quiz_get_attempt_data` | `mod_quiz_get_user_attempts` |
| `resource` / `url` / `page` | n/a (content is in `core_course_get_contents[*].modules[*].contents`) | same | n/a |
| `label` | n/a (not exposed by the REST API; ask the user to paste inline course-page text) | n/a | n/a |
| `attendance` | `mod_attendance_get_attendances` | `mod_attendance_get_session` | `mod_attendance_get_user_sessions` |

Anything **not** in `core_course_get_contents` is a module that needs its own `mod_*` endpoint.

## The "empty list" diagnostic

When the CLI returns `[]` for a module that the user can see in the browser:

1. **It's not a permissions issue** — the web service token either returns the module or errors with a `nopermissions` / `exception` code, not a silent empty.
2. **It's almost always that the module type needs a dedicated endpoint.** `core_course_get_contents` only describes the module (id, name, modname, url, attachments of resources). It does NOT fetch the module's content (forum posts, quiz questions, assignment submissions).
3. Check the `modname` field in the JSON returned by `content <course_id>`. If it starts with `forum` / `quiz` / `wiki` / `glossary` / `choice` / `feedback` / `data` / `lti` / `h5pactivity`, the module needs a dedicated `mod_*_get_*` endpoint.

Concrete example: a course has a forum module that does NOT appear in `assignments` (which uses `mod_assign_get_assignments`) — that endpoint only covers `assign` type, not `forum`. Need `mod_forum_get_forums_by_courses`.

## Modern vs legacy endpoint convention

Many Moodle web service functions come in two versions. The pattern is consistent across modules:

| Modern (Moodle 3.7+, ~2019) | Legacy |
|---|---|
| `mod_forum_get_forum_discussions` | `mod_forum_get_forum_discussions_paginated` |
| `mod_forum_get_discussion_posts` | `mod_forum_get_forum_discussion_posts` |
| `mod_quiz_get_user_attempts` (newer) | `mod_quiz_get_user_attempts` (older) |

When the modern endpoint returns an error, **try the legacy name** before giving up. The CLI's forum functions implement this fallback automatically.

How to detect which version your Moodle instance is on: hit any modern endpoint with a dummy `forumid` / `discussionid` and check the error code. Pre-3.7 typically returns `invalidparameter` or `invalidrecord`; post-3.7 with bad data returns the same. To be safe, **always code the fallback** — the modern endpoint has been stable since 2019, but the user might be on a self-hosted old instance.

## Author/structure differences between modern and legacy responses

| Field | Modern | Legacy |
|---|---|---|
| Post author | `post['author']['fullname']` | `post['userfullname']` |
| Post parent | `post['parentid']` | `post['parent']` |
| File URL | `attachment['url']` | `attachment['fileurl']` |
| Post time | `post['timecreated']` | `post['modified']` |

The forum code in the CLI handles both by checking `p.get("author")` and falling back to `p.get("userfullname", "")`. Pattern is reusable for any module.

## Adding a new module command — recipe

When the user asks for a module type the CLI doesn't yet support (e.g. "show me my quiz attempts"):

1. **Find the right endpoints** in the table above or by grepping `moodle_dl/moodle/mods/` in the Moodle-DL source. The file naming matches the module name: `quiz.py`, `wiki.py`, etc.
2. **Add the API function** in the relevant section of `moodle_cli.py` (e.g. Courses & Content, Assignments, etc.).
3. **Register it in `COMMANDS`** dict with a one-line description.
4. **Add the dispatch case** in `main()` (one of: no-args, single-arg, optional-list-of-ints, or a new branch). Use `_format_array_params("courseids", [courseid])` for array params — Moodle expects `courseids[0]=X&courseids[1]=Y`, NOT `courseids=[X,Y]`.
5. **Always emit both the raw and `_plain` (HTML-stripped) version** of any text field. LLM consumers of the JSON prefer plain text; humans reviewing the JSON sometimes want the raw HTML.
6. **Test it against a real course** before claiming it works. `python3 moodle_cli.py <command> <id>` is the only honest verification.

## Constants & quirks

- All API params are strings (`str(courseid)`) — Moodle rejects ints in some endpoints.
- Empty `intro` / `message` come back as `""`, not `null`. Use `or ""` when reading.
- `duedate` / `cutoffdate` are Unix timestamps in **UTC**. Convert to local with `datetime.fromtimestamp(ts, tz=timezone.utc).astimezone()`.
- Forum `cmid` (course-module id, from `core_course_get_contents`) differs from `id` (forum-instance id, from `mod_forum_get_forums_by_courses`). Use `cmid` for URLs, `id` for forum-specific API calls.
- Token errors are usually HTTP 200 with a JSON body containing `errorcode: "invalidtoken"`. The CLI's `_moodle_call` raises `MoodleAPIError` for these.
