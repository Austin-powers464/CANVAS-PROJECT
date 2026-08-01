# Canvas Assignment AI Agent

A Windows desktop app that watches your Canvas courses and keeps a live,
always-on-screen list of assignments you still need to submit. Built with
Python and [customtkinter](https://github.com/TomSchimansky/CustomTkinter) —
no browser tab required.

Canvas is the source of truth: the app never guesses whether something is
submitted, it asks Canvas. An optional AI layer (planned) will only handle
things like summarizing or prioritizing — never the submitted/not-submitted
decision itself.

## Features

- Corner-locked window that stays out of your way (snaps back if dragged,
  still resizable)
- Minimize to system tray instead of closing
- Auto-refreshes on a configurable interval, without freezing the UI
- Color-coded urgency (overdue / due today / due soon / later), sorted
  soonest-due first
- Click a card to open the assignment directly in Canvas
- Desktop notifications for new, due-soon, and overdue assignments (with
  spam prevention — each notification only fires once)
- Settings screen for Canvas URL, access token, refresh interval, and
  notification preferences — no config files to hand-edit
- Canvas access token stored in Windows Credential Manager, never in the
  database or in plain text
- A slightly excessive completion celebration: fullscreen takeover,
  confetti, a dancing banana, a 3-reel slot machine with weighted phone-time
  rewards, and a synthesized fanfare — because finishing homework should
  feel like something

## Status: running on mock data

Real Canvas API access wasn't available while this was originally built, so
the app ships with **mock mode** on by default (Settings → "Use sample
data") and fabricates a realistic set of sample assignments. The real
Canvas-calling code (`canvas/client.py`, `canvas/courses.py`,
`canvas/assignments.py`, `canvas/submissions.py`) is already written against
the actual Canvas REST API and takes over automatically the moment mock mode
is turned off — no code changes needed.

### Switching to real Canvas data

1. In Canvas: **Account → Settings → New Access Token**, generate a token.
2. In the app, click the **⚙** Settings button.
3. Turn off **"Use sample data (mock mode)"**.
4. Enter your Canvas URL (e.g. `https://yourschool.instructure.com`) and
   paste the access token.
5. Click **Save**. The app re-syncs immediately using the real Canvas API.

## Getting started

### Run from source

```powershell
cd canvas-agent
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe app.py
```

### Run the packaged app

A prebuilt `CanvasAgent.exe` isn't committed to this repo (build artifacts
don't belong in git), but you can build your own:

```powershell
cd canvas-agent
.\venv\Scripts\python.exe -m pip install pyinstaller
.\venv\Scripts\pyinstaller.exe CanvasAgent.spec --noconfirm
```

The finished executable lands in `canvas-agent/dist/CanvasAgent.exe` — copy
it wherever you like and run it directly, no Python install required.

## Project structure

```text
canvas-agent/
├── app.py                 # entry point: wires everything together
├── config.py               # paths, default settings
│
├── canvas/                 # Canvas API integration
│   ├── client.py            # real HTTP client (pagination, auth)
│   ├── courses.py           # active courses
│   ├── assignments.py       # assignments per course
│   ├── submissions.py       # a student's submission for an assignment
│   ├── mode.py               # mock-vs-real switch (settings-driven)
│   └── mock_data.py          # fake sample data used in mock mode
│
├── core/                   # Canvas-independent business logic
│   ├── sync.py               # orchestrates the full refresh cycle
│   ├── status.py             # submission status model + filtering
│   ├── priority.py           # non-AI urgency scoring
│   ├── dates.py               # due-date parsing/formatting helpers
│   ├── notifications.py      # desktop notifications, spam-guarded
│   └── sound.py               # synthesized celebration fanfare
│
├── ui/                     # customtkinter UI
│   ├── window.py              # main window, corner-lock, celebration view
│   ├── assignment_card.py    # one assignment row
│   ├── settings_dialog.py    # settings popup
│   ├── tray.py                 # system tray icon
│   ├── celebration.py         # celebration sequencing
│   ├── celebration_canvas.py # banana background + confetti (single canvas)
│   ├── slot_machine.py        # bonus-spin reward widget
│   └── animated_gif.py        # generic animated-GIF label
│
├── storage/                # persistence
│   ├── database.py            # SQLite cache of the incomplete list
│   └── credentials.py         # Canvas token via Windows Credential Manager
│
└── assets/                 # bundled images (dancing_banana_hd.gif)
```

## Tech stack

- **Python 3** + **customtkinter** for the UI
- **SQLite** (stdlib `sqlite3`) for the local assignment cache
- **keyring** for secure token storage (Windows Credential Manager)
- **requests** for the real Canvas API calls
- **pystray** for the system tray icon
- **plyer** for Windows desktop notifications
- **Pillow** for image/GIF handling
- **PyInstaller** for packaging into a standalone `.exe`

## Notes on the assets

`assets/dancing_banana_hd.gif` is a found meme image used for a personal,
non-commercial hobby project. If you fork this repo for something more
serious, swap it for something you have the rights to use.

## Roadmap

- [x] Canvas connection layer (mock + real, same interface)
- [x] Assignment retrieval + submission-status filtering
- [x] Desktop UI with live refresh
- [x] Background sync
- [x] Desktop notifications
- [x] Packaging into a Windows `.exe`
- [ ] Real Canvas credentials wired in (blocked on Canvas API access)
- [ ] AI assistant layer (summarization, prioritization, daily planning) —
      explicitly kept separate from the submitted/not-submitted decision,
      which always comes from Canvas
