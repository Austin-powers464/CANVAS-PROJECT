# Canvas Agent

A small Windows desktop app that watches your Canvas courses and keeps a
live list of assignments you still need to submit.

## Status

Running in **mock mode** (Settings -> "Use sample data") with fake sample
assignments, since real Canvas API access isn't available until Aug 8. The
Canvas-calling code (`canvas/client.py`, `canvas/courses.py`,
`canvas/assignments.py`, `canvas/submissions.py`) is already written against
the real API and will be used automatically once mock mode is turned off.

## Run it

```powershell
.\venv\Scripts\python.exe app.py
```

## Switching to real Canvas data (after Aug 8)

1. In Canvas: Account -> Settings -> New Access Token, generate a token.
2. In the app, click the ⚙ Settings button.
3. Turn off "Use sample data (mock mode)".
4. Enter your Canvas URL (e.g. `https://yourschool.instructure.com`) and
   paste the access token.
5. Click Save. The app re-syncs immediately using the real Canvas API.

The token is stored in Windows Credential Manager (via `keyring`), never
in the database or in plain text.
