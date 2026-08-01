"""Fake Canvas data shaped like the real Canvas REST API responses.

Used while mock mode is on (Settings -> "Use sample data"), i.e. until
real Canvas API access + a token are available. Due dates are generated
relative to "now" so the app always has something overdue, due today,
due tomorrow, etc. no matter when you run it.

The shapes here intentionally mirror the real API:
- Courses:      https://canvas.instructure.com/doc/api/courses.html
- Assignments:  https://canvas.instructure.com/doc/api/assignments.html
- Submissions:  https://sso.canvaslms.com/doc/api/submissions.html
"""

from datetime import datetime, timedelta

_NOW = datetime.now()


def _iso(delta: timedelta) -> str:
    return (_NOW + delta).strftime("%Y-%m-%dT%H:%M:%SZ")


_MOCK_COURSES = [
    {"id": 1001, "name": "Physics 101", "course_code": "PHYS101", "enrollment_state": "active"},
    {"id": 1002, "name": "AP Calculus", "course_code": "CALC-AP", "enrollment_state": "active"},
    {"id": 1003, "name": "English Literature", "course_code": "ENG201", "enrollment_state": "active"},
]

# course_id -> list of assignments (Canvas Assignment object shape, trimmed to what we use)
_MOCK_ASSIGNMENTS = {
    1001: [
        {
            "id": 5001,
            "course_id": 1001,
            "name": "Lab Report 4",
            "due_at": _iso(timedelta(hours=-6)),  # overdue
            "html_url": "https://canvas.example.edu/courses/1001/assignments/5001",
            "submission_types": ["online_upload"],
        },
        {
            "id": 5002,
            "course_id": 1001,
            "name": "Reading Quiz 3",
            "due_at": _iso(timedelta(days=10)),
            "html_url": "https://canvas.example.edu/courses/1001/assignments/5002",
            "submission_types": ["online_quiz"],
        },
    ],
    1002: [
        {
            "id": 5003,
            "course_id": 1002,
            "name": "Homework 7",
            "due_at": _iso(timedelta(hours=18)),  # due tomorrow-ish
            "html_url": "https://canvas.example.edu/courses/1002/assignments/5003",
            "submission_types": ["online_upload"],
        },
        {
            "id": 5004,
            "course_id": 1002,
            "name": "Unit 3 Test Review",
            "due_at": _iso(timedelta(hours=3)),  # due today
            "html_url": "https://canvas.example.edu/courses/1002/assignments/5004",
            "submission_types": ["none"],
        },
        {
            "id": 5005,
            "course_id": 1002,
            "name": "Homework 6",
            "due_at": _iso(timedelta(days=-3)),
            "html_url": "https://canvas.example.edu/courses/1002/assignments/5005",
            "submission_types": ["online_upload"],
        },
    ],
    1003: [
        {
            "id": 5006,
            "course_id": 1003,
            "name": "Essay Draft 2",
            "due_at": _iso(timedelta(days=5)),
            "html_url": "https://canvas.example.edu/courses/1003/assignments/5006",
            "submission_types": ["online_text_entry"],
            "points_possible": 50,
        },
        {
            "id": 5007,
            "course_id": 1003,
            "name": "Discussion: Chapter 9",
            "due_at": _iso(timedelta(days=2)),
            "html_url": "https://canvas.example.edu/courses/1003/assignments/5007",
            "submission_types": ["discussion_topic"],
        },
    ],
}

# (course_id, assignment_id) -> Canvas Submission object shape, trimmed to what we use
_MOCK_SUBMISSIONS = {
    (1001, 5001): {"workflow_state": "unsubmitted", "submitted_at": None},
    (1001, 5002): {"workflow_state": "unsubmitted", "submitted_at": None},
    (1002, 5003): {"workflow_state": "unsubmitted", "submitted_at": None},
    (1002, 5004): {"workflow_state": "unsubmitted", "submitted_at": None},
    # already submitted -> should be filtered OUT of the incomplete list
    (1002, 5005): {"workflow_state": "submitted", "submitted_at": _iso(timedelta(days=-1))},
    # graded -> should be filtered OUT
    (1003, 5006): {
        "workflow_state": "graded",
        "submitted_at": _iso(timedelta(days=-2)),
        "score": 45,
        "grade": "45",
        "graded_at": _iso(timedelta(days=-1)),
    },
    (1003, 5007): {"workflow_state": "unsubmitted", "submitted_at": None},
}

_MOCK_ENROLLMENT_GRADES = [
    {"course_id": 1001, "current_score": 91.4, "current_grade": "A-"},
    {"course_id": 1002, "current_score": 84.2, "current_grade": "B"},
    {"course_id": 1003, "current_score": 95.0, "current_grade": "A"},
]


def get_mock_courses() -> list[dict]:
    return _MOCK_COURSES


def get_mock_assignments(course_id: int) -> list[dict]:
    return _MOCK_ASSIGNMENTS.get(course_id, [])


def get_mock_submission(course_id: int, assignment_id: int) -> dict:
    return _MOCK_SUBMISSIONS.get((course_id, assignment_id), {"workflow_state": "unsubmitted", "submitted_at": None})


def get_mock_enrollment_grades() -> list[dict]:
    return _MOCK_ENROLLMENT_GRADES
