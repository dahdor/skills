# Quick lookups

Some requests are a single fact: when the exam is, who teaches a section, what the rubric weighs. Do not load the whole course for those. This is the short path.

## Path

1. **Search.** `moodle_cli.py search <keyword>`. It usually returns the module or file that holds the answer.
2. **Read the matching file.** Download it with token auth (see [`moodle-resource-download.md`](moodle-resource-download.md)) and read only the part that matters.
3. **Check the forums.** `forum-list <course_id>`, then `forum-discussions <forum_id>`, then `forum-read <discussion_id>`. The news or announcements forum carries the highest-signal posts.
4. **Report honestly.** Say what you checked and name the channel the institution actually uses for that fact. Do not fill the gap with a web search: schedules and institutional facts on the open web are usually stale or wrong.

## Extracting text

- **PDF:** `pdftotext -layout` when it is installed. Otherwise `uv run --with pymupdf python -c "import fitz; print(fitz.open('file.pdf')[0].get_text())"`.
- **DOCX:** `unzip -p file.docx word/document.xml` and strip the tags, or use `python-docx` in an ephemeral environment.
- **Scanned PDF:** a text extraction that returns nothing means the file is image-only. Say so; do not invent its content.

## Pitfalls

1. **Do not load the whole course.** `content <course_id>` returns every module of a normal course. Use `search` first, and `content` only when the search returns nothing.
2. **`label` modules are blind spots.** Their content is inline HTML that the REST API does not expose, so introductory text, a rubric or a schedule posted as a label is invisible to the CLI. If the answer sounds like it would be in the course introduction, say it is probably a label and ask the user to paste it.
3. **An empty forum is information.** `numdiscussions: 0` means nobody has posted yet; it is not an error.
4. **Distinguish "not there" from "I did not look".** Four targeted calls across search, the obvious file, the news forum and one or two labels support a defensible "not in Moodle". Two calls do not.
5. **Do not guess institutional facts.** If Moodle does not have it, name the real channel (the group chat, the instructor, the department office) and stop.

## Report when the answer is missing

```
Could not find <fact> in Moodle for <course>. Checked:
- Announcements and forums: <result>
- <file>: <what it contains and why it does not answer the question>
- <other source>: <result>

The channel this course uses for that is <group chat / instructor / department office>.
```

List what you checked, so the user can fill the gap or point to another source.
