#!/usr/bin/env python3
"""
Moodle CLI — interact with Moodle LMS REST API.
Self-contained; only requires the `requests` library.

Credentials are loaded from environment variables:
  MOODLE_URL   — REST API endpoint (e.g. https://.../webservice/rest/server.php)
  MOODLE_TOKEN — web service token

Usage:
  python3 moodle_cli.py <command> [args...]
  python3 moodle_cli.py courses
  python3 moodle_cli.py deadlines
  python3 moodle_cli.py dashboard
"""

import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

try:
    import requests
except ImportError:
    print("ERROR: 'requests' package is required. Install: pip install requests")
    sys.exit(1)

# ---------------------------------------------------------------------------
# Credential loading
# ---------------------------------------------------------------------------

def _load_env():
    """Load .env files into os.environ, mimicking python-dotenv behavior."""
    env_paths = [
        os.path.join(os.getcwd(), ".env"),
    ]
    for env_path in env_paths:
        if not os.path.isfile(env_path):
            continue
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, _, val = line.partition("=")
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    if key and key not in os.environ:
                        os.environ[key] = val
        except OSError:
            pass


_load_env()

MOODLE_URL = os.getenv("MOODLE_URL", "")
MOODLE_TOKEN = os.getenv("MOODLE_TOKEN", "")
MOODLE_LOGIN_URL = os.getenv("MOODLE_LOGIN_URL", "")
MOODLE_USERNAME = os.getenv("MOODLE_USERNAME", "")
MOODLE_PASSWORD = os.getenv("MOODLE_PASSWORD", "")

# ---------------------------------------------------------------------------
# API client
# ---------------------------------------------------------------------------


class MoodleAPIError(Exception):
    """Raised when the Moodle API returns an error."""

    def __init__(self, error_code: str, message: str, function: str = ""):
        self.error_code = error_code
        self.message = message
        self.function = function
        super().__init__(f"Moodle API error [{error_code}] in {function}: {message}")


def _moodle_call(function: str, params: dict | None = None) -> dict | list:
    """Call a Moodle REST API function and return the parsed JSON response."""
    if not MOODLE_URL or not MOODLE_TOKEN:
        raise MoodleAPIError(
            "missing_config",
            "MOODLE_URL and MOODLE_TOKEN must be set in the environment or in .env",
            function,
        )

    request_params = {
        "wstoken": MOODLE_TOKEN,
        "wsfunction": function,
        "moodlewsrestformat": "json",
    }
    if params:
        request_params.update(params)

    try:
        rsp = requests.get(MOODLE_URL, params=request_params, timeout=30)
    except requests.RequestException as e:
        raise MoodleAPIError("network_error", str(e), function) from e

    if rsp.status_code != 200:
        raise MoodleAPIError(
            "http_error",
            f"HTTP {rsp.status_code}: {rsp.text[:200]}",
            function,
        )

    data = rsp.json()

    if isinstance(data, dict) and "errorcode" in data:
        raise MoodleAPIError(
            data.get("errorcode", "unknown"),
            data.get("message", "Unknown error"),
            function,
        )

    return data


def _format_array_params(key: str, values: list) -> dict:
    """Format a list for Moodle's array parameter convention.

    e.g. _format_array_params('courseids', [5, 10])
         -> {'courseids[0]': 5, 'courseids[1]': 10}
    """
    return {f"{key}[{i}]": v for i, v in enumerate(values)}


# ---------------------------------------------------------------------------
# Cached user ID
# ---------------------------------------------------------------------------

_user_id_cache: int | None = None


def _get_user_id() -> int:
    global _user_id_cache
    if _user_id_cache is not None:
        return _user_id_cache
    data = _moodle_call("core_webservice_get_site_info")
    _user_id_cache = data.get("userid", 0)
    return _user_id_cache


# ---------------------------------------------------------------------------
# Helper: strip HTML
# ---------------------------------------------------------------------------


def _strip_html(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"<[^>]+>", " ", text).strip()


# ---------------------------------------------------------------------------
# Courses & Content
# ---------------------------------------------------------------------------


def get_site_info() -> dict:
    """Get site info and current user details."""
    return _moodle_call("core_webservice_get_site_info")


def get_my_courses() -> list[dict]:
    """Get all courses the current user is enrolled in."""
    user_id = _get_user_id()
    data = _moodle_call("core_enrol_get_users_courses", {"userid": str(user_id)})
    if not isinstance(data, list):
        return []
    return [
        {
            "id": c.get("id", 0),
            "fullname": c.get("fullname", ""),
            "shortname": c.get("shortname", ""),
            "category": c.get("category", 0),
            "progress": c.get("progress"),
            "format": c.get("format", ""),
            "startdate": c.get("startdate", 0),
            "enddate": c.get("enddate", 0),
        }
        for c in data
    ]


def get_course_content(courseid: int) -> list[dict]:
    """Get sections and modules for a specific course."""
    data = _moodle_call("core_course_get_contents", {"courseid": str(courseid)})
    if not isinstance(data, list):
        return []
    sections = []
    for s in data:
        modules = []
        for m in s.get("modules", []) or []:
            contents = m.get("contents")
            modules.append(
                {
                    "id": m.get("id", 0),
                    "name": m.get("name", ""),
                    "modname": m.get("modname", ""),
                    "url": m.get("url"),
                    "contents": contents,
                }
            )
        sections.append(
            {
                "name": s.get("name", ""),
                "section": s.get("section", 0),
                "visible": s.get("visible", 1),
                "uservisible": s.get("uservisible", True),
                "modules": modules,
            }
        )
    return sections


def get_forums_by_course(courseid: int) -> list[dict]:
    """Get all forums in a course (intro, type, cutoff dates, # discussions).

    Uses `mod_forum_get_forums_by_courses`. Returns a compact summary
    (HTML stripped) plus raw intro for callers that want the full text.
    """
    data = _moodle_call(
        "mod_forum_get_forums_by_courses",
        _format_array_params("courseids", [courseid]),
    )
    if not isinstance(data, list):
        return []
    result = []
    for f in data:
        intro_raw = f.get("intro") or ""
        result.append(
            {
                "id": f.get("id", 0),
                "cmid": f.get("cmid", 0),
                "course": f.get("course", 0),
                "name": f.get("name", ""),
                "type": f.get("type", ""),
                "intro": intro_raw,
                "intro_plain": _strip_html(intro_raw),
                "duedate": f.get("duedate", 0),
                "cutoffdate": f.get("cutoffdate", 0),
                "numdiscussions": f.get("numdiscussions", 0),
                "cancreatediscussions": f.get("cancreatediscussions", False),
                "url": f.get("url"),
            }
        )
    return result


def get_forum_discussions(forumid: int, page: int = 0, perpage: int = 20) -> list[dict]:
    """Get discussion threads in a forum.

    Uses `mod_forum_get_forum_discussions` (Moodle 3.7+). Older versions
    fall back to `mod_forum_get_forum_discussions_paginated` automatically.
    """
    try:
        data = _moodle_call(
            "mod_forum_get_forum_discussions",
            {"forumid": str(forumid), "page": str(page), "perpage": str(perpage)},
        )
    except MoodleAPIError as e:
        # Pre-3.7 fallback
        if "invalidrecord" in (e.error_code or "").lower() or "mod_forum_get_forum_discussions" in (e.function or ""):
            data = _moodle_call(
                "mod_forum_get_forum_discussions_paginated",
                {"forumid": str(forumid), "page": str(page), "perpage": str(perpage)},
            )
        else:
            raise

    discussions = data.get("discussions", []) if isinstance(data, dict) else []
    result = []
    for d in discussions:
        message_raw = d.get("message") or ""
        result.append(
            {
                "id": d.get("id", 0),
                "discussion": d.get("discussion", 0),
                "name": d.get("name", ""),
                "subject": d.get("subject", ""),
                "userfullname": d.get("userfullname", ""),
                "userid": d.get("userid", 0),
                "created": d.get("created", 0),
                "modified": d.get("modified", 0),
                "timemodified": d.get("timemodified", 0),
                "message": message_raw,
                "message_plain": _strip_html(message_raw),
                "numreplies": d.get("numreplies", 0),
                "pinned": d.get("pinned", False),
                "url": d.get("url"),
            }
        )
    return result


def get_discussion_posts(discussionid: int) -> list[dict]:
    """Get all posts in a discussion thread (including nested replies).

    Uses `mod_forum_get_discussion_posts` (Moodle 3.7+). Posts are returned
    in display order with attachments (if any) per post.
    """
    try:
        data = _moodle_call(
            "mod_forum_get_discussion_posts",
            {"discussionid": str(discussionid), "sortby": "created", "sortdirection": "ASC"},
        )
    except MoodleAPIError as e:
        if "invalidrecord" in (e.error_code or "").lower():
            # Pre-3.7 fallback
            data = _moodle_call(
                "mod_forum_get_forum_discussion_posts",
                {"discussionid": str(discussionid), "sortby": "created", "sortdirection": "ASC"},
            )
        else:
            raise

    posts = data.get("posts", []) if isinstance(data, dict) else []
    result = []
    for p in posts:
        author = p.get("author") or {}
        message_raw = p.get("message") or ""
        attachments = []
        for att in p.get("attachments", []) or []:
            attachments.append(
                {
                    "filename": att.get("filename") or att.get("name") or "",
                    "url": att.get("url") or att.get("fileurl") or "",
                    "filesize": att.get("filesize", 0),
                    "mimetype": att.get("mimetype", ""),
                }
            )
        result.append(
            {
                "id": p.get("id", 0),
                "discussionid": p.get("discussionid", 0),
                "parentid": p.get("parentid", 0),
                "subject": p.get("subject", ""),
                "message": message_raw,
                "message_plain": _strip_html(message_raw),
                "author_fullname": author.get("fullname") or p.get("userfullname", ""),
                "author_id": author.get("id") or p.get("userid", 0),
                "timecreated": p.get("timecreated", 0),
                "timemodified": p.get("timemodified", 0),
                "iswordcount": p.get("iswordcount", False),
                "attachments": attachments,
            }
        )
    return result


def search_course_materials(query: str) -> list[dict]:
    """Search across all course materials by query string (client-side)."""
    needle = query.lower().strip()
    results = []
    for course in get_my_courses():
        try:
            sections = get_course_content(course["id"])
        except MoodleAPIError:
            continue
        for section in sections:
            section_name = section.get("name") or ""
            for module in section.get("modules", []):
                name = module.get("name") or ""
                filenames = [
                    c.get("filename", "")
                    for c in (module.get("contents") or [])
                    if isinstance(c, dict)
                ]
                haystack = " ".join([name, section_name, *filenames]).lower()
                if needle and needle in haystack:
                    results.append(
                        {
                            "title": name,
                            "url": module.get("url") or "",
                            "content": section_name,
                            "course_name": course.get("fullname"),
                        }
                    )
    return results


def get_course_announcements(courseid: int | None = None) -> list[dict]:
    """Get announcements from course news forums."""
    if courseid:
        courses = [c for c in get_my_courses() if c["id"] == courseid]
    else:
        courses = get_my_courses()

    if not courses:
        return []

    course_ids = [c["id"] for c in courses]
    course_map = {c["id"]: c["fullname"] for c in courses}

    try:
        forums_data = _moodle_call(
            "mod_forum_get_forums_by_courses",
            _format_array_params("courseids", course_ids),
        )
    except MoodleAPIError:
        return []

    forums_list = (
        forums_data if isinstance(forums_data, list) else forums_data.get("forums", [])
    )

    announcements = []
    for forum in forums_list:
        if forum.get("type", "") != "news":
            continue
        forum_id = forum.get("id", 0)
        course_id = forum.get("course", 0)
        course_name = course_map.get(course_id, "")

        try:
            disc_data = _moodle_call(
                "mod_forum_get_discussions",
                {"forumid": str(forum_id), "perpage": "20"},
            )
        except MoodleAPIError:
            continue

        discussion_list = (
            disc_data.get("discussions", [])
            if isinstance(disc_data, dict)
            else disc_data
        )
        for disc in discussion_list:
            message = _strip_html(disc.get("message", ""))
            created = disc.get("created", 0) or disc.get("timemodified", 0)
            announcements.append(
                {
                    "id": disc.get("id", 0),
                    "subject": disc.get("subject", ""),
                    "message": message,
                    "course": course_name,
                    "author": disc.get("userfullname", ""),
                    "date": created,
                    "date_formatted": (
                        datetime.fromtimestamp(created, tz=timezone.utc).isoformat()
                        if created > 0
                        else ""
                    ),
                }
            )

    announcements.sort(key=lambda x: x["date"], reverse=True)
    return announcements


def get_recent_activity(since: int | None = None) -> list[dict]:
    """Get recent activity across courses."""
    if since is None:
        since = int(datetime.now(timezone.utc).timestamp()) - 7 * 86400

    activities = []
    for course in get_my_courses():
        try:
            data = _moodle_call(
                "core_course_get_updates_since",
                {"courseid": str(course["id"]), "since": str(since)},
            )
            instances = data.get("instances", []) if isinstance(data, dict) else []
            for inst in instances:
                activities.append(
                    {
                        "course": course["fullname"],
                        "type": "update",
                        "description": f"Update in {inst.get('component', 'unknown')}: {inst.get('name', '')}",
                        "timestamp": inst.get("timecreated", since),
                        "timestamp_formatted": datetime.fromtimestamp(
                            inst.get("timecreated", since), tz=timezone.utc
                        ).isoformat(),
                        "url": None,
                    }
                )
        except MoodleAPIError:
            continue

    if not activities:
        try:
            for g in _get_course_grades_overview():
                if g["grade"]:
                    activities.append(
                        {
                            "course": g["course_name"],
                            "type": "grade",
                            "description": f"Grade: {g['grade']}",
                            "timestamp": since,
                            "timestamp_formatted": datetime.fromtimestamp(
                                since, tz=timezone.utc
                            ).isoformat(),
                            "url": None,
                        }
                    )
        except Exception:
            pass

    activities.sort(key=lambda x: x["timestamp"], reverse=True)
    return activities


# ---------------------------------------------------------------------------
# Assignments & Deadlines
# ---------------------------------------------------------------------------


def get_assignments(courseids: list[int] | None = None) -> list[dict]:
    """Get assignments, optionally filtered by course IDs."""
    params = None
    if courseids:
        params = _format_array_params("courseids", courseids)

    data = _moodle_call("mod_assign_get_assignments", params)
    courses_data = data.get("courses", []) if isinstance(data, dict) else []

    result = []
    for course in courses_data:
        course_id = course.get("id", 0)
        course_name = course.get("fullname", "")
        for assign in course.get("assignments", []):
            result.append(
                {
                    "id": assign.get("id", 0),
                    "name": assign.get("name", ""),
                    "duedate": assign.get("duedate", 0),
                    "cutoffdate": assign.get("cutoffdate", 0),
                    "intro": assign.get("intro"),
                    "courseid": course_id,
                    "coursename": course_name,
                }
            )
    return result


def get_assignment_status(assignid: int) -> dict:
    """Get submission and grading status for an assignment."""
    data = _moodle_call(
        "mod_assign_get_submission_status", {"assignid": str(assignid)}
    )
    lastattempt = data.get("lastattempt", {})
    submission = lastattempt.get("submission", {})
    assignment_info = data.get("assignment", data.get("config", {}))

    return {
        "submission_status": submission.get("status"),
        "grading_status": lastattempt.get("gradingstatus"),
        "duedate": assignment_info.get("duedate", 0),
        "cutoffdate": assignment_info.get("cutoffdate", 0),
        "extensionduedate": lastattempt.get("extensionduedate", 0),
        "late": lastattempt.get("late", False),
        "submitted": submission.get("status") == "submitted",
        "graded": lastattempt.get("graded", False),
    }


def get_upcoming_deadlines() -> list[dict]:
    """Get upcoming assignment deadlines sorted by due date."""
    assignments = get_assignments()
    now = int(datetime.now(timezone.utc).timestamp())
    upcoming = [a for a in assignments if a["duedate"] > now and a["duedate"] > 0]

    result = []
    for assign in upcoming:
        submitted = False
        submission_status = None
        try:
            status = get_assignment_status(assign["id"])
            submitted = status["submitted"]
            submission_status = status["submission_status"]
        except Exception:
            pass

        result.append(
            {
                "assignment_id": assign["id"],
                "assignment_name": assign["name"],
                "course_name": assign["coursename"],
                "duedate": assign["duedate"],
                "duedate_formatted": datetime.fromtimestamp(
                    assign["duedate"], tz=timezone.utc
                ).isoformat(),
                "submitted": submitted,
                "submission_status": submission_status,
            }
        )

    result.sort(key=lambda x: x["duedate"])
    return result


def get_overdue_assignments() -> list[dict]:
    """Get unsubmitted assignments past their due date."""
    assignments = get_assignments()
    now = int(datetime.now(timezone.utc).timestamp())
    overdue = []

    for assign in assignments:
        if assign["duedate"] <= 0 or assign["duedate"] >= now:
            continue
        try:
            status = get_assignment_status(assign["id"])
        except Exception:
            continue
        if status["submitted"]:
            continue

        days_overdue = (now - assign["duedate"]) // 86400
        overdue.append(
            {
                "id": assign["id"],
                "name": assign["name"],
                "course": assign["coursename"],
                "duedate": assign["duedate"],
                "duedate_formatted": datetime.fromtimestamp(
                    assign["duedate"], tz=timezone.utc
                ).isoformat(),
                "days_overdue": days_overdue,
                "submission_status": status["submission_status"],
            }
        )

    overdue.sort(key=lambda x: x["days_overdue"], reverse=True)
    return overdue


def get_actionable_tasks() -> list[dict]:
    """Get prioritized list of tasks needing action."""
    assignments = get_assignments()
    now = int(datetime.now(timezone.utc).timestamp())
    tasks = []

    urgency_order = {"overdue": 0, "due_soon": 1, "upcoming": 2, "recently_graded": 3, "no_due_date": 4}

    for assign in assignments:
        try:
            status = get_assignment_status(assign["id"])
        except Exception:
            continue

        submitted = status["submitted"]
        graded = status["graded"]
        duedate = assign["duedate"]

        if not submitted:
            if duedate > 0 and duedate < now:
                urgency = "overdue"
            elif duedate > 0 and (duedate - now) < 3 * 86400:
                urgency = "due_soon"
            elif duedate > 0:
                urgency = "upcoming"
            else:
                urgency = "no_due_date"
        elif graded:
            urgency = "recently_graded"
        else:
            continue  # submitted but not graded — no action needed

        task_status = "graded" if (submitted and graded) else ("submitted" if submitted else (status["submission_status"] or "not_started"))

        duedate_formatted = None
        if duedate > 0:
            duedate_formatted = datetime.fromtimestamp(duedate, tz=timezone.utc).isoformat()

        tasks.append(
            {
                "id": assign["id"],
                "name": assign["name"],
                "course": assign["coursename"],
                "duedate": duedate,
                "duedate_formatted": duedate_formatted,
                "status": task_status,
                "urgency": urgency,
                "type": "assignment",
            }
        )

    tasks.sort(
        key=lambda t: (
            urgency_order.get(t["urgency"], 99),
            t["duedate"] if t["duedate"] > 0 else float("inf"),
        )
    )
    return tasks


# ---------------------------------------------------------------------------
# Grades & Progress
# ---------------------------------------------------------------------------


def _get_course_grades_overview() -> list[dict]:
    """Get grade overview for all courses."""
    user_id = _get_user_id()
    data = _moodle_call(
        "gradereport_overview_get_course_grades", {"userid": str(user_id)}
    )

    courses = get_my_courses()
    course_map = {c["id"]: c["fullname"] for c in courses}

    grades = data.get("grades", []) if isinstance(data, dict) else []
    return [
        {
            "courseid": g.get("courseid", 0),
            "course_name": course_map.get(g.get("courseid", 0), "Unknown"),
            "grade": g.get("grade", ""),
            "rank": g.get("rank"),
        }
        for g in grades
    ]


def _get_course_grades_detail(courseid: int) -> list[dict]:
    """Get detailed grade items for a course."""
    user_id = _get_user_id()
    data = _moodle_call(
        "gradereport_user_get_grade_items",
        {"courseid": str(courseid), "userid": str(user_id)},
    )

    user_grades = data.get("usergrades", [])
    if not user_grades:
        return []

    grade_items_raw = user_grades[0].get("gradeitems", [])
    result = []
    for item in grade_items_raw:
        itemname = item.get("itemname", "")
        if isinstance(itemname, dict):
            itemname = itemname.get("value", "")

        result.append(
            {
                "itemname": itemname,
                "grade": item.get("gradeformatted") or item.get("grade"),
                "percentage": item.get("percentageformatted") or item.get("percentage"),
                "feedback": item.get("feedback"),
            }
        )
    return result


def get_grades(courseid: int | None = None) -> list[dict]:
    """Get grade overview or detailed grades for a course."""
    if courseid:
        return _get_course_grades_detail(courseid)
    return _get_course_grades_overview()


def get_course_progress(courseid: int | None = None) -> list[dict]:
    """Get completion progress for courses."""
    user_id = _get_user_id()
    results = []

    if courseid:
        courses = [c for c in get_my_courses() if c["id"] == courseid]
    else:
        courses = get_my_courses()

    for course in courses:
        cid = course["id"]
        progress_percentage = course.get("progress")
        completed = 0
        total = 0

        try:
            data = _moodle_call(
                "core_completion_get_course_completion_status",
                {"courseid": str(cid), "userid": str(user_id)},
            )
            statuses = data.get("status", []) if isinstance(data, dict) else []
            total = len(statuses)
            completed = sum(1 for s in statuses if s.get("complete", False))
            if total > 0:
                progress_percentage = round((completed / total) * 100, 1)
        except MoodleAPIError:
            try:
                assignments = get_assignments(courseids=[cid])
                total = len(assignments)
                if total > 0:
                    submitted_count = 0
                    for a in assignments:
                        try:
                            if get_assignment_status(a["id"])["submitted"]:
                                submitted_count += 1
                        except Exception:
                            pass
                    completed = submitted_count
                    progress_percentage = round((submitted_count / total) * 100, 1)
            except Exception:
                pass

        results.append(
            {
                "courseid": cid,
                "coursename": course["fullname"],
                "progress_percentage": progress_percentage,
                "completed_activities": completed,
                "total_activities": total,
            }
        )

    return results


def get_course_health(courseid: int) -> dict:
    """Health check for a course: progress, grades, unsubmitted/overdue counts."""
    now = int(datetime.now(timezone.utc).timestamp())
    course_name = ""
    progress = None

    for c in get_my_courses():
        if c["id"] == courseid:
            course_name = c["fullname"]
            progress = c.get("progress")
            break

    grade = None
    try:
        for item in _get_course_grades_detail(courseid):
            if item["grade"] and "course" in item["itemname"].lower():
                grade = item["grade"]
                break
    except Exception:
        pass

    assignments = get_assignments(courseids=[courseid])
    total_assignments = len(assignments)
    unsubmitted_count = 0
    overdue_count = 0

    for assign in assignments:
        try:
            status = get_assignment_status(assign["id"])
        except Exception:
            continue
        if not status["submitted"]:
            unsubmitted_count += 1
            if assign["duedate"] > 0 and assign["duedate"] < now:
                overdue_count += 1

    last_activity = None
    try:
        sections = get_course_content(courseid)
        last_ts = 0
        for section in sections:
            for module in section.get("modules", []):
                for content in (module.get("contents") or []):
                    ts = content.get("timemodified", 0) or content.get("timecreated", 0)
                    if ts and ts > last_ts:
                        last_ts = ts
        if last_ts > 0:
            last_activity = datetime.fromtimestamp(last_ts, tz=timezone.utc).isoformat()
    except Exception:
        pass

    return {
        "courseid": courseid,
        "coursename": course_name,
        "progress": progress,
        "grade": grade,
        "unsubmitted_count": unsubmitted_count,
        "overdue_count": overdue_count,
        "total_assignments": total_assignments,
        "last_activity": last_activity,
    }


# ---------------------------------------------------------------------------
# Calendar & Events
# ---------------------------------------------------------------------------


def get_upcoming_events() -> list[dict]:
    """Get upcoming calendar events."""
    data = _moodle_call("core_calendar_get_calendar_upcoming_view")
    events = data.get("events", []) if isinstance(data, dict) else []
    return [
        {
            "id": e.get("id", 0),
            "name": e.get("name", ""),
            "formattedtime": e.get("formattedtime", ""),
            "url": e.get("url", ""),
            "description": e.get("description", ""),
            "popupname": e.get("popupname", ""),
        }
        for e in events
    ]


# ---------------------------------------------------------------------------
# Dashboards & Aggregations
# ---------------------------------------------------------------------------


def semester_dashboard() -> dict:
    """Combined overview: courses, upcoming deadlines, grades."""
    courses = get_my_courses()
    deadlines = get_upcoming_deadlines()
    grade_overview = _get_course_grades_overview()

    recent_grades = [
        {"itemname": g["course_name"], "grade": g["grade"], "percentage": None, "feedback": None}
        for g in grade_overview
        if g["grade"]
    ]

    dashboard_courses = []
    for c in courses:
        course_grade = next(
            (g["grade"] for g in grade_overview if g["courseid"] == c["id"] and g["grade"]),
            None,
        )
        dashboard_courses.append(
            {
                "id": c["id"],
                "fullname": c["fullname"],
                "shortname": c["shortname"],
                "progress": c["progress"],
                "grade": course_grade,
            }
        )

    return {
        "courses": dashboard_courses,
        "upcoming_deadlines": deadlines,
        "recent_grades": recent_grades,
    }


def daily_briefing() -> dict:
    """Daily summary: overdue, today's deadlines, grades, events, tasks."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    overdue_items = get_overdue_assignments()

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)
    ts_start = int(today_start.timestamp())
    ts_end = int(today_end.timestamp())

    today_deadlines = [d for d in get_upcoming_deadlines() if ts_start <= d["duedate"] < ts_end]

    recent_grades = [
        {"itemname": g["course_name"], "grade": g["grade"], "percentage": None, "feedback": None}
        for g in _get_course_grades_overview()
        if g["grade"]
    ]

    upcoming_events = get_upcoming_events()

    urgency_counts: dict[str, int] = {}
    for t in get_actionable_tasks():
        urgency_counts[t["urgency"]] = urgency_counts.get(t["urgency"], 0) + 1
    actionable_summary = [{"urgency": k, "count": v} for k, v in urgency_counts.items()]

    return {
        "date": today,
        "overdue_count": len(overdue_items),
        "today_deadlines": today_deadlines,
        "recent_grades": recent_grades,
        "upcoming_events": upcoming_events,
        "actionable_tasks_summary": actionable_summary,
    }


def weekly_review() -> dict:
    """Weekly summary of submitted/graded counts, deadlines, overdue, progress."""
    now = datetime.now(timezone.utc)
    week_start = now - timedelta(days=now.weekday())
    week_start_ts = int(week_start.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    week_end = week_start + timedelta(days=7)
    week_end_ts = int(week_end.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())

    submitted_count = 0
    for a in get_assignments():
        if a["duedate"] > 0 and week_start_ts <= a["duedate"] < week_end_ts:
            try:
                if get_assignment_status(a["id"])["submitted"]:
                    submitted_count += 1
            except Exception:
                pass

    graded_count = sum(1 for g in _get_course_grades_overview() if g["grade"])

    upcoming_deadlines = [
        d
        for d in get_upcoming_deadlines()
        if week_start_ts <= d["duedate"] < week_end_ts + 7 * 86400
    ]

    overdue_count = len(get_overdue_assignments())
    progress_summary = get_course_progress()

    return {
        "week_start": week_start.strftime("%Y-%m-%d"),
        "week_end": week_end.strftime("%Y-%m-%d"),
        "submitted_count": submitted_count,
        "graded_count": graded_count,
        "upcoming_deadlines": upcoming_deadlines,
        "overdue_count": overdue_count,
        "progress_summary": progress_summary,
    }


def get_study_load() -> dict:
    """Study load analysis: assignment distribution by week."""
    assignments = [a for a in get_assignments() if a["duedate"] > 0]

    if not assignments:
        return {
            "weeks": [],
            "total_assignments": 0,
            "heaviest_week": None,
            "average_per_week": 0.0,
        }

    week_map: dict[str, list] = defaultdict(list)
    for a in assignments:
        dt = datetime.fromtimestamp(a["duedate"], tz=timezone.utc)
        monday = dt.date() - timedelta(days=dt.weekday())
        week_map[monday.isoformat()].append(a)

    weeks = []
    for week_start_str, week_assignments in sorted(week_map.items()):
        monday = datetime.strptime(week_start_str, "%Y-%m-%d").date()
        sunday = monday + timedelta(days=6)
        course_names = sorted(set(a["coursename"] for a in week_assignments))
        count = len(week_assignments)

        if count <= 2:
            load_level = "light"
        elif count <= 4:
            load_level = "medium"
        else:
            load_level = "heavy"

        weeks.append(
            {
                "week_start": week_start_str,
                "week_end": sunday.isoformat(),
                "assignment_count": count,
                "courses": course_names,
                "load_level": load_level,
            }
        )

    heaviest = max(weeks, key=lambda w: w["assignment_count"]) if weeks else None
    total = sum(w["assignment_count"] for w in weeks)
    avg = round(total / len(weeks), 1) if weeks else 0.0

    return {
        "weeks": weeks,
        "total_assignments": total,
        "heaviest_week": heaviest["week_start"] if heaviest else None,
        "average_per_week": avg,
    }


# ---------------------------------------------------------------------------
# Natural language query
# ---------------------------------------------------------------------------


_QUESTION_KEYWORDS: dict[str, list[str]] = {
    "deadlines": ["deadline", "due", "due date", "overdue", "late", "submit", "entrega", "venc"],
    "grades": ["grade", "score", "mark", "result", "gpa", "nota", "calific"],
    "courses": ["course", "class", "enroll", "progress", "curso", "clase", "materia"],
    "assignments": ["assignment", "homework", "task", "project", "tarea", "trabajo", "asign"],
    "announcements": ["announcement", "news", "notice", "forum", "post", "anuncio", "noticia", "aviso"],
    "schedule": ["schedule", "calendar", "event", "upcoming", "timetable", "calendario", "evento"],
    "search": ["search", "find", "look for", "material", "resource", "buscar", "encontrar"],
}


def ask_moodle(question: str) -> dict:
    """Natural language query routed to the right data sources."""
    question_lower = question.lower()
    data_sources_used = []
    relevant_items = []
    answer_parts = []

    sources_to_fetch = set()
    for source, keywords in _QUESTION_KEYWORDS.items():
        if any(kw in question_lower for kw in keywords):
            sources_to_fetch.add(source)

    if not sources_to_fetch:
        sources_to_fetch = {"deadlines", "courses"}

    if "deadlines" in sources_to_fetch:
        try:
            deadlines = get_upcoming_deadlines()
            data_sources_used.append("upcoming_deadlines")
            for d in deadlines[:5]:
                relevant_items.append({"type": "deadline", "data": d})
            answer_parts.append(
                f"You have {len(deadlines)} upcoming deadline(s)."
                if deadlines
                else "You have no upcoming deadlines."
            )
        except Exception as e:
            answer_parts.append(f"Could not fetch deadlines: {e}")

    if "grades" in sources_to_fetch:
        try:
            grades = _get_course_grades_overview()
            data_sources_used.append("grades_overview")
            for g in grades:
                if g["grade"]:
                    relevant_items.append({"type": "grade", "data": g})
            graded = [g for g in grades if g["grade"]]
            if graded:
                answer_parts.append(f"Grades available for {len(graded)} course(s).")
        except Exception as e:
            answer_parts.append(f"Could not fetch grades: {e}")

    if "courses" in sources_to_fetch:
        try:
            courses = get_my_courses()
            data_sources_used.append("my_courses")
            for c in courses:
                relevant_items.append(
                    {
                        "type": "course",
                        "data": {"id": c["id"], "name": c["fullname"], "progress": c.get("progress")},
                    }
                )
            answer_parts.append(f"You are enrolled in {len(courses)} course(s).")
        except Exception as e:
            answer_parts.append(f"Could not fetch courses: {e}")

    if "assignments" in sources_to_fetch:
        try:
            tasks = get_actionable_tasks()
            data_sources_used.append("actionable_tasks")
            urgent = [t for t in tasks if t["urgency"] in ("overdue", "due_soon")]
            if urgent:
                relevant_items.extend([{"type": "task", "data": t} for t in urgent[:5]])
                answer_parts.append(f"You have {len(urgent)} urgent task(s).")
        except Exception as e:
            answer_parts.append(f"Could not fetch assignments: {e}")

    if "announcements" in sources_to_fetch:
        try:
            announcements = get_course_announcements()
            data_sources_used.append("course_announcements")
            for a in announcements[:5]:
                relevant_items.append({"type": "announcement", "data": a})
            if announcements:
                answer_parts.append(f"There are {len(announcements)} recent announcement(s).")
        except Exception as e:
            answer_parts.append(f"Could not fetch announcements: {e}")

    if "schedule" in sources_to_fetch:
        try:
            events = get_upcoming_events()
            data_sources_used.append("upcoming_events")
            for e in events[:5]:
                relevant_items.append({"type": "event", "data": e})
            if events:
                answer_parts.append(f"You have {len(events)} upcoming event(s).")
        except Exception as e:
            answer_parts.append(f"Could not fetch events: {e}")

    if "search" in sources_to_fetch:
        search_query = question_lower
        for word in ["search", "find", "look for", "buscar", "encontrar"]:
            search_query = search_query.replace(word, "")
        search_query = search_query.strip()
        if search_query:
            try:
                results = search_course_materials(search_query)
                data_sources_used.append("search")
                for r in results[:5]:
                    relevant_items.append({"type": "search_result", "data": r})
                if results:
                    answer_parts.append(f"Found {len(results)} result(s) for '{search_query}'.")
                else:
                    answer_parts.append(f"No results found for '{search_query}'.")
            except Exception as e:
                answer_parts.append(f"Could not search: {e}")

    answer_text = " ".join(answer_parts) if answer_parts else "No relevant information found."
    return {
        "question": question,
        "answer": answer_text,
        "data_sources": data_sources_used,
        "relevant_items": relevant_items,
    }


# ---------------------------------------------------------------------------
# Assignment Analysis
# ---------------------------------------------------------------------------


def _extract_requirements_from_intro(intro: str | None) -> list[dict]:
    """Parse assignment intro text to extract requirements."""
    if not intro:
        return []

    clean_text = _strip_html(intro)
    clean_text = re.sub(r"\s+", " ", clean_text).strip()
    sentences = re.split(r"(?<=[.!?])\s+", clean_text)

    deliverable_kw = ["submit", "write", "create", "develop", "design", "implement", "build",
                      "prepare", "present", "report", "essay", "paper", "project",
                      "entreg", "escrib", "crear", "desarroll", "implement"]
    format_kw = ["format", "length", "words", "pages", "font", "size", "spacing",
                 "apa", "mla", "docx", "pdf", "pptx", "formato", "págin"]
    constraint_kw = ["must", "should", "required", "mandatory", "must not", "do not",
                     "cannot", "limit", "maximum", "minimum", "obligatori", "requerid"]
    evaluation_kw = ["grade", "score", "rubric", "criteria", "evaluat", "assess",
                     "weight", "percent", "point", "nota", "criterio", "evalu"]
    deadline_kw = ["deadline", "due", "submit by", "no later than", "before",
                   "fecha límite", "plazo", "entrega"]

    requirements = []
    for sentence in sentences:
        s_lower = sentence.lower()
        if len(sentence.strip()) < 5:
            continue

        if any(kw in s_lower for kw in format_kw):
            category = "format"
        elif any(kw in s_lower for kw in evaluation_kw):
            category = "evaluation"
        elif any(kw in s_lower for kw in deadline_kw):
            category = "deadline"
        elif any(kw in s_lower for kw in deliverable_kw):
            category = "deliverable"
        elif any(kw in s_lower for kw in constraint_kw):
            category = "constraint"
        else:
            category = "deliverable"

        if any(kw in s_lower for kw in ["must", "required", "mandatory", "obligatori"]):
            priority = "must"
        elif any(kw in s_lower for kw in ["should", "recommend"]):
            priority = "should"
        else:
            priority = "optional"

        requirements.append(
            {
                "requirement": sentence.strip(),
                "category": category,
                "priority": priority,
                "source": "intro",
            }
        )

    return requirements


def analyze_assignment(assignid: int) -> dict:
    """Comprehensive analysis of an assignment."""
    now = int(datetime.now(timezone.utc).timestamp())
    assignments = get_assignments()
    assignment = next((a for a in assignments if a["id"] == assignid), None)
    if not assignment:
        raise MoodleAPIError("not_found", f"Assignment {assignid} not found", "analyze_assignment")

    submission_status = None
    submitted = False
    graded = False
    try:
        status_data = get_assignment_status(assignid)
        submission_status = status_data["submission_status"]
        submitted = status_data["submitted"]
        graded = status_data["graded"]
    except Exception:
        pass

    duedate = assignment["duedate"]
    days_remaining = None
    if duedate > 0:
        days_remaining = (duedate - now) // 86400
    is_overdue = duedate > 0 and duedate < now and not submitted

    duedate_formatted = None
    if duedate > 0:
        duedate_formatted = datetime.fromtimestamp(duedate, tz=timezone.utc).isoformat()

    intro = assignment.get("intro")
    requirements = _extract_requirements_from_intro(intro)
    has_intro = intro is not None and len(intro.strip()) > 0
    intro_length = len(intro) if intro else 0

    course_progress = None
    try:
        for p in get_course_progress(courseid=assignment["courseid"]):
            if p["courseid"] == assignment["courseid"]:
                course_progress = p["progress_percentage"]
                break
    except Exception:
        pass

    course_grade = None
    try:
        for item in _get_course_grades_detail(assignment["courseid"]):
            if item["grade"] and assignment["name"].lower() in item["itemname"].lower():
                course_grade = item["grade"]
                break
    except Exception:
        pass

    relevant_materials_count = 0
    try:
        for section in get_course_content(assignment["courseid"]):
            for module in section.get("modules", []):
                if module.get("contents") or module.get("url"):
                    relevant_materials_count += 1
    except Exception:
        pass

    return {
        "assignment_id": assignid,
        "assignment_name": assignment["name"],
        "course_name": assignment["coursename"],
        "status": submission_status,
        "submitted": submitted,
        "graded": graded,
        "duedate": duedate,
        "duedate_formatted": duedate_formatted,
        "days_remaining": days_remaining,
        "is_overdue": is_overdue,
        "intro_length": intro_length,
        "has_intro": has_intro,
        "requirements_count": len(requirements),
        "requirements": requirements[:10],
        "relevant_materials_count": relevant_materials_count,
        "course_progress": course_progress,
        "course_grade": course_grade,
    }


def extract_assignment_requirements(assignid: int) -> dict:
    """Extract structured requirements from an assignment."""
    assignments = get_assignments()
    assignment = next((a for a in assignments if a["id"] == assignid), None)
    if not assignment:
        raise MoodleAPIError("not_found", f"Assignment {assignid} not found", "extract_assignment_requirements")

    intro = assignment.get("intro")
    clean_intro = _strip_html(intro) if intro else None

    all_requirements = _extract_requirements_from_intro(intro)

    deliverables = [r["requirement"] for r in all_requirements if r["category"] == "deliverable"]
    constraints = [r["requirement"] for r in all_requirements if r["category"] == "constraint"]
    evaluation_criteria = [r["requirement"] for r in all_requirements if r["category"] == "evaluation"]
    deadlines = [r["requirement"] for r in all_requirements if r["category"] == "deadline"]

    if assignment["duedate"] > 0:
        deadlines.append(
            f"Official due date: {datetime.fromtimestamp(assignment['duedate'], tz=timezone.utc).isoformat()}"
        )

    if not deliverables and clean_intro:
        deliverables.append("Complete the assignment as described")

    summary_parts = []
    if deliverables:
        summary_parts.append(f"Deliverables: {len(deliverables)}")
    if constraints:
        summary_parts.append(f"Constraints: {len(constraints)}")
    if evaluation_criteria:
        summary_parts.append(f"Evaluation criteria: {len(evaluation_criteria)}")
    if deadlines:
        summary_parts.append(f"Deadlines: {len(deadlines)}")

    summary = f"Assignment '{assignment['name']}' in {assignment['coursename']}"
    if summary_parts:
        summary += " — " + ", ".join(summary_parts)

    return {
        "assignment_id": assignid,
        "assignment_name": assignment["name"],
        "course_name": assignment["coursename"],
        "intro": clean_intro,
        "requirements": all_requirements,
        "deliverables": deliverables,
        "constraints": constraints,
        "evaluation_criteria": evaluation_criteria,
        "deadlines": deadlines,
        "summary": summary,
    }


def _extract_keywords_from_name(name: str) -> list[str]:
    """Extract meaningful keywords from a name."""
    stop_words = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
        "being", "have", "has", "had", "do", "does", "did", "will", "would",
        "could", "should", "may", "might", "shall", "can", "this", "that",
        "these", "those", "it", "its", "not", "no", "lab", "hw", "homework",
        "task", "assignment", "project", "work", "exercise", "lesson",
    }
    words = re.findall(r"[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ]{3,}", name)
    return [w.lower() for w in words if w.lower() not in stop_words]


def _compute_relevance_score(text: str, keywords: list[str]) -> float:
    """Compute relevance score based on keyword matches."""
    if not text or not keywords:
        return 0.0
    text_lower = text.lower()
    matches = sum(1 for kw in keywords if kw in text_lower)
    return min(matches / max(len(keywords), 1), 1.0) if matches > 0 else 0.0


def find_relevant_materials(assignid: int) -> dict:
    """Find course content relevant to a specific assignment."""
    assignments = get_assignments()
    assignment = next((a for a in assignments if a["id"] == assignid), None)
    if not assignment:
        raise MoodleAPIError("not_found", f"Assignment {assignid} not found", "find_relevant_materials")

    courseid = assignment["courseid"]
    keywords = _extract_keywords_from_name(assignment["name"])
    if assignment.get("intro"):
        intro_clean = _strip_html(assignment["intro"])
        intro_words = re.findall(r"[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ]{3,}", intro_clean)
        intro_keywords = [w.lower() for w in intro_words[:20]]
        all_keywords = list(dict.fromkeys(keywords + intro_keywords))
    else:
        all_keywords = keywords

    content_items = []
    try:
        for section in get_course_content(courseid):
            section_name = section.get("name", "")
            for module in section.get("modules", []):
                mod_name = module.get("name", "")
                mod_text = f"{section_name} {mod_name}"
                score = _compute_relevance_score(mod_text, all_keywords)
                for c in (module.get("contents") or []):
                    fname = c.get("filename", "")
                    if fname:
                        score = max(score, _compute_relevance_score(fname, all_keywords))

                if score > 0 or not all_keywords:
                    content_items.append(
                        {
                            "title": mod_name or section_name,
                            "type": module.get("modname", "unknown"),
                            "course_name": assignment["coursename"],
                            "relevance_score": round(score, 2),
                            "url": module.get("url"),
                            "description": None,
                            "section": section_name,
                        }
                    )
    except Exception:
        pass

    content_items.sort(key=lambda x: x["relevance_score"], reverse=True)
    content_items = content_items[:20]

    search_results = []
    if keywords:
        try:
            search_query = " ".join(keywords[:5])
            for r in search_course_materials(search_query)[:10]:
                score = _compute_relevance_score(
                    f"{r.get('title', '')} {r.get('content', '')}", all_keywords
                )
                search_results.append(
                    {
                        "title": r.get("title", ""),
                        "type": "search_result",
                        "course_name": r.get("course_name") or assignment["coursename"],
                        "relevance_score": round(score, 2),
                        "url": r.get("url"),
                        "description": r.get("content"),
                        "section": None,
                    }
                )
        except Exception:
            pass

    return {
        "assignment_id": assignid,
        "assignment_name": assignment["name"],
        "course_name": assignment["coursename"],
        "course_content_items": content_items,
        "search_results": search_results,
        "total_count": len(content_items) + len(search_results),
    }


def decompose_task(assignid: int) -> dict:
    """Break an assignment into subtasks."""
    assignments = get_assignments()
    assignment = next((a for a in assignments if a["id"] == assignid), None)
    if not assignment:
        raise MoodleAPIError("not_found", f"Assignment {assignid} not found", "decompose_task")

    requirements_data = extract_assignment_requirements(assignid)
    deliverables = requirements_data["deliverables"]
    constraints = requirements_data["constraints"]

    section_names = []
    try:
        section_names = [
            s.get("name", "")
            for s in get_course_content(assignment["courseid"])
            if s.get("name")
        ]
    except Exception:
        pass

    subtasks = []
    sid = 0

    # Phase 1: Understanding
    sid += 1
    subtasks.append(
        {
            "id": str(sid),
            "title": "Understand the assignment",
            "description": f"Read and analyze the assignment for '{assignment['name']}'. Identify all requirements, deliverables, and constraints.",
            "estimated_effort": "low",
            "dependencies": [],
            "category": "research",
        }
    )

    # Phase 2: Research
    if section_names:
        sid += 1
        topic_list = ", ".join(section_names[:5])
        subtasks.append(
            {
                "id": str(sid),
                "title": "Review course materials",
                "description": f"Study relevant course sections: {topic_list}. Take notes on key concepts.",
                "estimated_effort": "medium",
                "dependencies": ["1"],
                "category": "research",
            }
        )

    # Phase 3: Plan
    sid += 1
    deps_for_plan = [str(sid - 1)] if len(subtasks) > 1 else ["1"]
    subtasks.append(
        {
            "id": str(sid),
            "title": "Create work plan",
            "description": f"Outline the structure and approach for {len(deliverables)} deliverable(s).",
            "estimated_effort": "low",
            "dependencies": deps_for_plan,
            "category": "writing",
        }
    )

    # Phase 4+: Deliverables
    for i, deliverable in enumerate(deliverables[:5]):
        sid += 1
        subtasks.append(
            {
                "id": str(sid),
                "title": f"Work on: {deliverable[:60]}{'...' if len(deliverable) > 60 else ''}",
                "description": deliverable,
                "estimated_effort": "high" if i < 2 else "medium",
                "dependencies": [str(sid - 1)],
                "category": "writing",
            }
        )

    # Phase: Review
    sid += 1
    subtasks.append(
        {
            "id": str(sid),
            "title": "Review and finalize",
            "description": f"Review all deliverables against {len(constraints)} constraint(s). Check formatting, citations, and completeness.",
            "estimated_effort": "medium",
            "dependencies": [str(sid - 1)],
            "category": "review",
        }
    )

    # Phase: Submit
    sid += 1
    subtasks.append(
        {
            "id": str(sid),
            "title": "Submit assignment",
            "description": f"Upload/submit the completed work through Moodle before the deadline.",
            "estimated_effort": "low",
            "dependencies": [str(sid - 1)],
            "category": "submission",
        }
    )

    critical_path = [s["id"] for s in subtasks]
    total_subtasks = len(subtasks)

    return {
        "assignment_id": assignid,
        "assignment_name": assignment["name"],
        "course_name": assignment["coursename"],
        "total_subtasks": total_subtasks,
        "subtasks": subtasks,
        "critical_path": critical_path,
        "estimated_total_effort": "high" if total_subtasks > 6 else "medium",
    }


def create_implementation_plan(assignid: int) -> dict:
    """Create a step-by-step implementation plan for an assignment."""
    assignments = get_assignments()
    assignment = next((a for a in assignments if a["id"] == assignid), None)
    if not assignment:
        raise MoodleAPIError("not_found", f"Assignment {assignid} not found", "create_implementation_plan")

    decomposition = decompose_task(assignid)
    try:
        materials = find_relevant_materials(assignid)
    except Exception:
        materials = {"course_content_items": [], "search_results": []}

    now = int(datetime.now(timezone.utc).timestamp())
    duedate = assignment["duedate"]
    days_remaining = None
    if duedate > 0:
        days_remaining = (duedate - now) // 86400

    duedate_formatted = None
    if duedate > 0:
        duedate_formatted = datetime.fromtimestamp(duedate, tz=timezone.utc).isoformat()

    all_materials = materials.get("course_content_items", []) + materials.get("search_results", [])

    steps = []
    for i, subtask in enumerate(decomposition["subtasks"]):
        relevant = [m["title"] for m in all_materials[:3] if m.get("title")]
        steps.append(
            {
                "step_number": i + 1,
                "title": subtask["title"],
                "description": subtask["description"],
                "subtask_ids": [subtask["id"]],
                "estimated_duration": (
                    "1-2 hours" if subtask["estimated_effort"] == "low"
                    else "3-5 hours" if subtask["estimated_effort"] == "medium"
                    else "1-2 days"
                ),
                "resources": relevant if relevant else [],
            }
        )

    milestones = [
        f"Requirements understood",
        f"Research completed",
        f"First draft ready",
        f"Review complete",
        f"Submitted before deadline",
    ]

    risk_factors = []
    if days_remaining is not None and days_remaining < 7:
        risk_factors.append(f"Tight deadline: only {days_remaining} day(s) remaining")
    if decomposition["total_subtasks"] > 6:
        risk_factors.append("Many subtasks — consider prioritizing the most critical ones")

    return {
        "assignment_id": assignid,
        "assignment_name": assignment["name"],
        "course_name": assignment["coursename"],
        "duedate": duedate,
        "duedate_formatted": duedate_formatted,
        "days_remaining": days_remaining,
        "total_steps": len(steps),
        "steps": steps,
        "milestones": milestones,
        "risk_factors": risk_factors,
    }


# ---------------------------------------------------------------------------
# Assignment submission
# ---------------------------------------------------------------------------


def submit_assignment(assign_id: int, filepath: str) -> dict:
    """Upload a file to a draft area and submit it to an assignment.

    Flow: webservice/upload.php (filearea=draft) → mod_assign_save_submission
    with plugindata[files_filemanager]=draft_id. Refuses if already submitted.
    """
    if not os.path.isfile(filepath):
        raise MoodleAPIError("file_not_found", f"No such file: {filepath}", "submit")

    status = get_assignment_status(assign_id)
    if status.get("submitted"):
        raise MoodleAPIError(
            "already_submitted", f"Assignment {assign_id} is already submitted", "submit"
        )

    # upload.php lives next to rest/server.php
    upload_url = MOODLE_URL.replace("/rest/server.php", "/upload.php")
    if upload_url == MOODLE_URL:
        upload_url = MOODLE_URL.rsplit("/", 1)[0] + "/upload.php"

    filename = os.path.basename(filepath)
    upload_params = {
        "token": MOODLE_TOKEN,  # upload.php is a legacy endpoint: uses `token`, not `wstoken`
        "filearea": "draft",
        "component": "user",
        "itemid": 0,
        "filepath": "/",
        "filename": filename,
    }
    try:
        with open(filepath, "rb") as fh:
            rsp = requests.post(
                upload_url, params=upload_params, files={"file": (filename, fh)}, timeout=60
            )
    except requests.RequestException as e:
        raise MoodleAPIError("network_error", str(e), "upload.php") from e

    if rsp.status_code != 200:
        raise MoodleAPIError(
            "http_error", f"HTTP {rsp.status_code}: {rsp.text[:300]}", "upload.php"
        )
    data = rsp.json()
    if isinstance(data, dict) and "errorcode" in data:
        raise MoodleAPIError(
            data["errorcode"], data.get("message", "upload failed"), "upload.php"
        )
    # upload.php returns a list with one file object per uploaded file
    if isinstance(data, list):
        data = data[0] if data else {}
    if isinstance(data, dict) and "itemid" not in data:
        raise MoodleAPIError(
            "upload_unexpected", json.dumps(data, ensure_ascii=False)[:300], "upload.php"
        )
    draft_id = data["itemid"]

    save_params = {
        "assignmentid": assign_id,
        "plugindata[files_filemanager]": draft_id,
    }
    # Moodle 4.1+ may require the submission statement checkbox.
    # NB: mod_assign_get_submission_status takes `assignid` (string), unlike
    # mod_assign_save_submission which takes `assignmentid` (int).
    raw = _moodle_call("mod_assign_get_submission_status", {"assignid": str(assign_id)})
    statement = raw.get("submissionstatement")
    if statement:
        save_params["submissionstatement"] = statement

    saved = _moodle_call("mod_assign_save_submission", save_params)

    result = get_assignment_status(assign_id)
    result["upload"] = {"draft_id": draft_id, "filename": filename, "save_submission": saved}
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _print_json(data):
    """Pretty-print data as JSON."""
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


COMMANDS = {
    "info": (get_site_info, "Get site info and user details"),
    "courses": (get_my_courses, "List enrolled courses"),
    "content": (get_course_content, "Get course sections/modules — arg: course_id"),
    "forum-list": (get_forums_by_course, "List forums in a course — arg: course_id"),
    "forum-discussions": (get_forum_discussions, "List discussions in a forum — args: forum_id [page [perpage]]"),
    "forum-read": (get_discussion_posts, "Read posts in a discussion — arg: discussion_id"),
    "search": (search_course_materials, "Search course materials — arg: query"),
    "announcements": (get_course_announcements, "Get announcements [course_id]"),
    "activity": (get_recent_activity, "Get recent activity [since_timestamp]"),
    "assignments": (get_assignments, "Get assignments [course_ids...]"),
    "assignment-status": (get_assignment_status, "Get assignment status — arg: assign_id"),
    "submit": (submit_assignment, "Submit a file to an assignment — args: assign_id file_path"),
    "deadlines": (get_upcoming_deadlines, "Upcoming deadlines"),
    "overdue": (get_overdue_assignments, "Overdue assignments"),
    "tasks": (get_actionable_tasks, "Actionable tasks"),
    "grades": (get_grades, "Grades [course_id]"),
    "progress": (get_course_progress, "Course progress [course_id]"),
    "health": (get_course_health, "Course health — arg: course_id"),
    "events": (get_upcoming_events, "Upcoming calendar events"),
    "dashboard": (semester_dashboard, "Semester dashboard"),
    "daily": (daily_briefing, "Daily briefing"),
    "weekly": (weekly_review, "Weekly review"),
    "study-load": (get_study_load, "Study load analysis"),
    "ask": (ask_moodle, "Natural language query — arg: question"),
    "analyze": (analyze_assignment, "Analyze assignment — arg: assign_id"),
    "requirements": (extract_assignment_requirements, "Extract assignment requirements — arg: assign_id"),
    "materials": (find_relevant_materials, "Find relevant materials — arg: assign_id"),
    "decompose": (decompose_task, "Decompose assignment — arg: assign_id"),
    "plan": (create_implementation_plan, "Implementation plan — arg: assign_id"),
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print("Moodle CLI — interact with Moodle LMS REST API\n")
        print("Usage: python3 moodle_cli.py <command> [args...]\n")
        print("Commands:")
        for name, (_, desc) in sorted(COMMANDS.items()):
            print(f"  {name:<22} {desc}")
        print("\nCredentials:")
        print(f"  MOODLE_URL={'✓ set' if MOODLE_URL else '✗ missing'}")
        print(f"  MOODLE_TOKEN={'✓ set' if MOODLE_TOKEN else '✗ missing'}")
        sys.exit(0)

    command = sys.argv[1]
    args = sys.argv[2:]

    if command not in COMMANDS:
        print(f"Unknown command: {command}")
        print(f"Run with --help to see available commands.")
        sys.exit(1)

    func, _ = COMMANDS[command]

    if not MOODLE_URL or not MOODLE_TOKEN:
        print("ERROR: MOODLE_URL and MOODLE_TOKEN must be set in the environment or in .env")
        sys.exit(1)

    try:
        # Commands that take no args
        if command in ("info", "courses", "deadlines", "overdue", "tasks",
                       "dashboard", "daily", "weekly", "study-load", "events"):
            result = func()

        # Commands that take one string arg
        elif command in ("search", "ask", "content", "assignment-status",
                         "health", "analyze", "requirements", "materials",
                         "decompose", "plan"):
            if not args:
                print(f"ERROR: '{command}' requires an argument")
                sys.exit(1)
            arg = int(args[0]) if command not in ("search", "ask") else args[0]
            result = func(arg)

        # Commands that take optional args
        elif command in ("announcements", "activity", "grades", "progress"):
            if args:
                arg = int(args[0]) if command != "activity" else int(args[0])
                result = func(arg)
            else:
                result = func()

        # Commands that take optional list of ints
        elif command == "assignments":
            if args:
                result = func([int(a) for a in args])
            else:
                result = func()

        # Forum commands: forum-list <course_id>; forum-discussions <forum_id> [page] [perpage]; forum-read <discussion_id>
        elif command == "forum-list":
            if not args:
                print("ERROR: 'forum-list' requires a course_id")
                sys.exit(1)
            result = func(int(args[0]))

        elif command == "forum-discussions":
            if not args:
                print("ERROR: 'forum-discussions' requires a forum_id")
                sys.exit(1)
            page = int(args[1]) if len(args) > 1 else 0
            perpage = int(args[2]) if len(args) > 2 else 20
            result = func(int(args[0]), page, perpage)

        elif command == "forum-read":
            if not args:
                print("ERROR: 'forum-read' requires a discussion_id")
                sys.exit(1)
            result = func(int(args[0]))

        elif command == "submit":
            if len(args) < 2:
                print("ERROR: 'submit' requires assign_id and file_path")
                sys.exit(1)
            result = func(int(args[0]), args[1])

        else:
            result = func()

        _print_json(result)

    except MoodleAPIError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
