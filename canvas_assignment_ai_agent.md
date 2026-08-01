# Canvas Assignment AI Agent

## Project Goal

Build a small desktop app that continuously checks a student's Canvas account and maintains a live list of assignments that still need to be completed.

The app should:

1. Connect to Canvas.
2. Find the user's active courses.
3. Fetch assignments from those courses.
4. Check each assignment's submission status.
5. Show incomplete assignments in a small desktop window.
6. Display useful information such as:
   - Course
   - Assignment name
   - Due date
   - Whether it is overdue
   - A clickable link to the assignment
7. Periodically refresh the data.
8. Automatically remove an assignment from the list once Canvas reports that it has been submitted.
9. Optionally show desktop notifications for assignments that are approaching their due dates.
10. Optionally use an AI model to summarize or prioritize assignments, while keeping the actual "submitted or not" determination based on Canvas data.

---

## Recommended Architecture

```text
                ┌─────────────────────┐
                │   Canvas LMS API    │
                └──────────┬──────────┘
                           │
                           ▼
                ┌─────────────────────┐
                │   Canvas Connector  │
                │  Authentication     │
                │  Courses            │
                │  Assignments        │
                │  Submissions        │
                └──────────┬──────────┘
                           │
                           ▼
                ┌─────────────────────┐
                │ Assignment Engine   │
                │                     │
                │ submitted?          │
                │ due date            │
                │ overdue?            │
                │ priority            │
                └──────────┬──────────┘
                           │
                           ▼
                ┌─────────────────────┐
                │ Local State / Cache │
                └──────────┬──────────┘
                           │
                           ▼
                ┌─────────────────────┐
                │ Desktop UI / Tray   │
                │                     │
                │  Math - HW 4        │
                │  Physics - Lab      │
                │  English - Essay    │
                └─────────────────────┘
```

---

## Important Design Decision: Use Canvas Data as the Source of Truth

The AI should **not** decide whether an assignment is submitted.

Canvas already exposes assignment and submission information through its API. The app should use that data to determine whether an assignment belongs in the incomplete list.

The AI layer should be optional and used for tasks such as:

- Summarizing assignment descriptions
- Explaining confusing instructions
- Prioritizing work
- Estimating which tasks are likely to take the longest
- Creating a natural-language daily plan

The core application should still work without an AI API.

This makes the app more reliable and reduces unnecessary API costs.

---

## Canvas Integration

Canvas provides REST APIs for assignments and submissions.

The application will need to:

1. Identify the Canvas instance URL.
2. Authenticate the user.
3. Get active courses.
4. Get assignments for those courses.
5. Get the current user's submission status.
6. Determine which assignments remain incomplete.

The Canvas Assignments API provides assignment information, while the Submissions API provides access to a student's submission data.

For a personal prototype, a Canvas access token may be the simplest authentication approach if the school's Canvas configuration allows it.

For a polished application intended for multiple users, OAuth 2.0 is the better architecture. Canvas Developer Keys can be used to support OAuth authorization.

Official documentation:

- Canvas Assignments API:
  https://canvas.instructure.com/doc/api/assignments.html
- Canvas Submissions API:
  https://sso.canvaslms.com/doc/api/submissions.html
- Canvas Developer Keys:
  https://sso.canvaslms.com/doc/api/file.developer_keys.html

---

## Suggested Technology Stack

### Option A: Python Desktop App

Recommended for a first version.

- Python
- `requests` for Canvas API calls
- `tkinter` or `customtkinter` for the desktop UI
- `sqlite3` for local storage
- `keyring` for securely storing credentials
- Windows notification library for reminders
- Optional OpenAI-compatible AI API for AI features

Advantages:

- Easy to develop
- Easy to debug
- Good for learning
- Fast to prototype

---

### Option B: Tauri Desktop App

Recommended if you eventually want a polished application.

- Frontend: HTML/CSS/JavaScript or TypeScript
- Backend: Rust
- Canvas API: HTTP requests
- Local database: SQLite
- System tray integration
- Native desktop notifications

Advantages:

- Lightweight
- Modern UI
- Better distribution experience
- Can run in the background

---

### Option C: Electron

Possible, but heavier than necessary for this project.

Use Electron if you are already comfortable with JavaScript/TypeScript and want to build the entire application using web technologies.

---

## Recommended MVP

Start with a simple Python application.

The first version should have:

```text
┌───────────────────────────────────┐
│ Canvas Assignments          [↻]   │
├───────────────────────────────────┤
│ 🔴 Physics                        │
│    Lab Report                     │
│    Due: Today                     │
│                                   │
│ 🟡 AP Calculus                    │
│    Homework 7                     │
│    Due: Tomorrow                  │
│                                   │
│ 🟢 English                        │
│    Essay Draft                    │
│    Due: Aug 5                     │
├───────────────────────────────────┤
│ Last updated: 2:31 PM             │
└───────────────────────────────────┘
```

The window should:

- Stay on top optionally
- Be resizable
- Have a minimize-to-tray option
- Have a refresh button
- Open an assignment in Canvas when clicked
- Refresh automatically every 5–15 minutes

---

## Assignment Filtering Logic

A simplified algorithm:

```python
for course in active_courses:
    assignments = get_assignments(course)

    for assignment in assignments:
        submission = get_submission(course, assignment)

        if assignment_is_relevant(assignment):
            if not submission_is_complete(submission):
                add_to_incomplete_list(assignment)
```

The exact definition of "complete" should account for different Canvas assignment types.

For example:

- Submitted online assignment → complete
- Submitted file → complete
- Submitted URL → complete
- Completed online quiz → complete
- Discussion participation → may require special handling
- `submission_type = none` → may need manual handling
- External tools → may require special handling

The app should avoid blindly treating every assignment as incomplete just because a submission object is missing.

---

## Handling Canvas Submission Status

A useful internal model could be:

```python
class AssignmentStatus:
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"
    GRADED = "graded"
    MISSING = "missing"
    EXEMPT = "exempt"
    UNKNOWN = "unknown"
```

The app can then decide which statuses appear in the reminder list.

For the simplest MVP:

```text
Show:
- NOT_STARTED
- IN_PROGRESS
- MISSING

Hide:
- SUBMITTED
- GRADED
- EXEMPT
```

The exact behavior should be configurable.

---

## Automatic Removal

The key behavior is:

```text
Initial check
      ↓
Assignment is incomplete
      ↓
Show in desktop window
      ↓
User submits assignment in Canvas
      ↓
Next background refresh
      ↓
Canvas reports submission
      ↓
Remove assignment from window
```

The app does not need to permanently store "completed" assignments.

Instead, Canvas should be treated as the source of truth.

This means the app can simply rebuild the incomplete list every time it refreshes.

---

## Local Database

SQLite is optional but useful.

Possible tables:

### assignments

```text
id
canvas_assignment_id
course_id
course_name
name
due_at
html_url
submission_status
last_checked
```

### settings

```text
canvas_url
refresh_interval
notifications_enabled
always_on_top
```

You probably do not need to store the Canvas access token directly in SQLite.

Use the operating system's secure credential storage instead.

---

## Background Refresh

The app should run a loop similar to:

```python
while app_is_running:
    assignments = sync_with_canvas()
    update_database(assignments)
    update_ui(assignments)
    sleep(refresh_interval)
```

A better implementation would use a background thread or asynchronous task so the UI never freezes while Canvas requests are running.

Suggested default:

```text
Refresh every 10 minutes
```

The user should be able to change this.

---

## AI Features

The AI component should be separate from the Canvas synchronization system.

Example:

```text
Canvas
  ↓
Incomplete assignments
  ↓
AI prioritization
  ↓
"Do this first" recommendations
```

The AI could generate:

> Priority 1: Physics Lab — due today  
> Priority 2: Calculus Homework — due tomorrow  
> Priority 3: English Essay — due Friday

It could also answer:

- "What should I work on tonight?"
- "Which assignment will probably take the longest?"
- "Summarize what I need to do for this assignment."
- "Make me a 2-hour homework plan."

The AI should receive only the assignment information needed for these tasks.

---

## Smart Prioritization

A basic non-AI priority score could be:

```text
Priority =
    due-date urgency
    + overdue status
    + estimated workload
    + assignment importance
```

Example:

```python
score = 0

if overdue:
    score += 100

if due_today:
    score += 80

if due_tomorrow:
    score += 50

if due_within_3_days:
    score += 30
```

The AI could later improve this by analyzing assignment descriptions.

---

## Notifications

The application could send a desktop notification when:

- A new incomplete assignment appears.
- An assignment is due within 24 hours.
- An assignment becomes overdue.
- A previously submitted assignment is detected as incomplete again due to a resubmission or Canvas state change.

Example:

```text
Canvas Reminder

Physics Lab Report is due today at 11:59 PM.
Click to open Canvas.
```

Avoid sending repeated notifications every refresh.

Store a notification timestamp locally.

---

## Security

This is extremely important.

Do not:

- Hard-code a Canvas access token into source code.
- Commit a token to GitHub.
- Store tokens in plain text.
- Send Canvas credentials to an AI model.

Instead:

```text
Canvas token
    ↓
OS secure credential store
    ↓
Canvas API client
```

For a multi-user application, OAuth is preferable.

---

## Suggested Project Structure

```text
canvas-agent/
│
├── app.py
├── config.py
│
├── canvas/
│   ├── client.py
│   ├── courses.py
│   ├── assignments.py
│   └── submissions.py
│
├── core/
│   ├── sync.py
│   ├── status.py
│   ├── priority.py
│   └── notifications.py
│
├── ui/
│   ├── window.py
│   ├── assignment_card.py
│   └── tray.py
│
├── ai/
│   ├── assistant.py
│   └── prompts.py
│
├── storage/
│   ├── database.py
│   └── credentials.py
│
├── requirements.txt
└── README.md
```

---

## Development Roadmap

### Phase 1 — Canvas Connection

Goal:

```text
Python → Canvas → Get courses
```

Test that the application can successfully retrieve the user's courses.

---

### Phase 2 — Assignment Retrieval

Add:

```text
Courses
   ↓
Assignments
   ↓
Assignment details
```

Display assignment names and due dates in the terminal first.

---

### Phase 3 — Submission Checking

Add:

```text
Assignment
   ↓
Current user's submission
   ↓
Submitted / Not Submitted
```

Test this against real assignments.

---

### Phase 4 — Incomplete Assignment Engine

Create a function:

```python
get_incomplete_assignments()
```

It should return a clean list of assignments that need attention.

---

### Phase 5 — Desktop UI

Build the small always-open window.

Add:

- Assignment cards
- Course names
- Due dates
- Overdue indicators
- Canvas links
- Refresh button

---

### Phase 6 — Background Sync

Add automatic refreshing.

Recommended starting interval:

```text
10 minutes
```

---

### Phase 7 — Notifications

Add Windows desktop notifications.

Prevent notification spam with local notification history.

---

### Phase 8 — AI Assistant

Only after the core app works reliably.

Add:

- Assignment summarization
- Priority recommendations
- Homework planning
- Natural-language questions

---

### Phase 9 — Packaging

Package the application into a Windows executable.

Potential result:

```text
CanvasAgent.exe
```

The user could launch it when Windows starts and keep it running in the system tray.

---

## Best Overall Approach

For your first version, I would build:

```text
Python
    +
Canvas REST API
    +
Tkinter/customtkinter
    +
SQLite
    +
Windows notifications
    +
Optional AI API
```

The core loop would be:

```text
START APP
   ↓
Authenticate with Canvas
   ↓
Get active courses
   ↓
Get assignments
   ↓
Get submission status
   ↓
Filter incomplete assignments
   ↓
Display them in desktop window
   ↓
Wait 10 minutes
   ↓
Repeat
```

The most important design choice is to make the **Canvas API responsible for determining completion** and use AI only for the parts where AI actually adds value.

This gives you a reliable assignment tracker first, and then you can turn it into a genuinely useful AI homework assistant.

---

## Potential Future Features

Once the MVP works, consider adding:

- System tray icon
- "Open Canvas" buttons
- Drag-to-reorder assignments
- Manual "snooze" reminders
- Calendar integration
- Daily homework summary
- Weekly workload graph
- AI-generated study schedule
- Assignment description summaries
- Natural-language search
- Voice commands
- Multiple Canvas accounts
- Mobile companion app
- Cross-device synchronization

---

## First Milestone

The best first milestone is **not** building the AI.

Build this first:

```text
Canvas API
    ↓
Get all assignments
    ↓
Check submissions
    ↓
Print incomplete assignments
```

Once that works perfectly, add the desktop window.

Then add notifications.

Then add AI.

That order keeps the project manageable and makes debugging much easier.
