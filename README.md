# Meeting Summarizer

> An AI-powered application that turns meeting audio recordings into structured, actionable intelligence — transcript, summary, key decisions, and action items.

Built as a 3-day technical screening assignment for **Unthinkable Solutions** internship.

---

## Overview

Meeting Summarizer takes a real meeting audio recording, transcribes it using OpenAI Whisper, then sends the transcript to GPT-4o-mini with a carefully engineered prompt to extract structured meeting intelligence — all in a single, clean web interface.

## Problem

After every meeting, someone has to manually re-listen or read through messy notes to extract what was decided, who has to do what, and by when. This is slow, error-prone, and inconsistent.

## Solution

Upload a meeting recording → get a structured report with:
- **Summary** — 3–5 sentence overview
- **Key Discussion Points** — what was talked about
- **Confirmed Decisions** — what was actually agreed (not just discussed)
- **Action Items** — Task | Owner | Deadline | Priority table

---

## Features

### Core (Official Requirements)
- ✅ Real audio file upload (multipart/form-data — actual bytes, no fake paths)
- ✅ OpenAI Whisper ASR transcription
- ✅ Full transcript display
- ✅ GPT-4o-mini meeting intelligence with engineered prompt
- ✅ Concise meeting summary
- ✅ Key discussion points
- ✅ Confirmed decisions extraction
- ✅ Action items with Task / Owner / Deadline / Priority
- ✅ Backend processing with REST API
- ✅ SQLite persistence

### Differentiators (Our Enhancements)
- 🟣 **Discussion vs. Decision separation** — clearly distinguishes what was talked about vs. what was decided
- 🟡 **Priority badges** — color-coded High / Medium / Low on action items
- 📋 **Meeting history panel** — sidebar lists all past meetings, click to reload any
- 📎 **Copy & Download** — export full intelligence as formatted `.txt`
- 🌙 **Collapsible transcript** — full text available but doesn't dominate the screen

---

## Architecture

```
Frontend (HTML/CSS/JS)
    │  POST /api/meetings (multipart — real audio bytes)
    ▼
FastAPI Backend
    ├── routes/meetings.py   — API endpoints + orchestration
    ├── services/asr.py      — OpenAI Whisper integration
    ├── services/llm.py      — GPT-4o-mini + prompt engineering
    └── database.py          — SQLite persistence
    │
    ├── Whisper API   → transcript
    └── GPT-4o-mini   → JSON: summary, key_points, decisions, action_items
    │
    SQLite (meetings.db)
```

---

## AI Pipeline

```
User selects audio file
        ↓
Frontend reads file bytes + sends via FormData
        ↓
Backend receives bytes → validates (type, size, empty)
        ↓
Bytes written to temp file → sent to OpenAI Whisper API
        ↓
Whisper returns real transcript text
        ↓
Transcript + engineered system prompt → GPT-4o-mini
        ↓
GPT returns structured JSON (json_object mode enforced)
        ↓
Backend validates + parses JSON (safe defaults on missing fields)
        ↓
Result saved to SQLite
        ↓
Frontend renders: Summary / Key Points / Decisions / Action Items / Transcript
```

---

## Tech Stack

| Layer | Technology | Why |
|-------|-----------|-----|
| Frontend | HTML + CSS + Vanilla JS | Zero dependencies, readable, fast |
| Backend | FastAPI (Python) | Async, auto-docs, clean multipart upload |
| ASR | OpenAI Whisper (`whisper-1`) | Industry-leading accuracy |
| LLM | OpenAI GPT-4o-mini | Structured JSON output, cost-efficient |
| Storage | SQLite (built-in `sqlite3`) | Zero config, meets assignment requirements |
| Validation | Pydantic v2 | Type-safe data contracts |
| Server | Uvicorn | Production-grade ASGI server |

---

## Project Structure

```
meeting-summarizer/
├── backend/
│   ├── main.py              # FastAPI app — entry point
│   ├── config.py            # Settings loaded from .env
│   ├── database.py          # SQLite setup and queries
│   ├── models/
│   │   └── schemas.py       # Pydantic data models
│   ├── routes/
│   │   └── meetings.py      # API endpoints
│   └── services/
│       ├── asr.py           # Whisper ASR service
│       └── llm.py           # GPT meeting intelligence service
├── frontend/
│   ├── index.html           # UI structure
│   ├── style.css            # Dark theme design system
│   └── app.js               # All frontend logic
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── ARCHITECTURE.md
├── ASSIGNMENT_ANALYSIS.md
└── INTERVIEW_NOTES.md
```

---

## Setup

### Prerequisites
- Python 3.10+
- An OpenAI API key with billing enabled

### Installation

```bash
# Clone the repository
git clone https://github.com/Priyangshu07/meeting-summarizer.git
cd meeting-summarizer

# Install dependencies
pip install -r requirements.txt

# Copy and fill environment variables
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```

---

## Environment Variables

```
OPENAI_API_KEY=your_openai_api_key_here
```

Only one variable is required. See `.env.example` for optional overrides.

---

## Running Locally

```bash
# From the project root
python -m uvicorn backend.main:app --reload --port 8001
```

Then open: **http://localhost:8001**

The API documentation is available at: **http://localhost:8001/docs**

---

## Usage

1. Open the app in your browser (`http://localhost:8001`)
2. Click **Upload Meeting Recording** or drag-and-drop an audio file
3. Supported formats: `.mp3`, `.mp4`, `.wav`, `.m4a`, `.ogg`, `.webm`, `.flac`, `.aac`
4. Maximum file size: **25 MB**
5. Click **Analyze Meeting**
6. Watch the real-time processing pipeline
7. View your structured meeting intelligence
8. Use **Copy** or **Download** to export the results
9. Click any past meeting in the **History** sidebar to reload it

---

## Example Output

```json
{
  "summary": "The Q4 product planning meeting covered the implementation of a push notification system for the mobile app, with specific timelines assigned to engineering, design, and marketing teams.",
  "key_points": [
    "Push notification system feasibility discussed — 3-week implementation estimate",
    "Firebase Cloud Messaging for Android, APNS for iOS",
    "Marketing campaign to launch 2 weeks before feature go-live",
    "Budget estimate of ₹50,000 for marketing"
  ],
  "decisions": [
    "Push notification feature approved for the current sprint",
    "Lisa to deliver notification UI designs by next Friday",
    "Raj to submit budget proposal by Wednesday"
  ],
  "action_items": [
    {
      "task": "Set up Firebase project and submit technical plan",
      "owner": "Tom",
      "deadline": "Monday",
      "priority": "High"
    },
    {
      "task": "Create three notification center design mockups",
      "owner": "Lisa",
      "deadline": "Friday",
      "priority": "High"
    },
    {
      "task": "Contact influencers and get quotes",
      "owner": "Raj",
      "deadline": "Thursday",
      "priority": "Medium"
    }
  ]
}
```

---

## Assignment Requirements Covered

| Requirement | Status |
|-------------|--------|
| Accept audio recording | ✅ |
| Integrate ASR / speech-to-text API | ✅ OpenAI Whisper |
| Generate transcript | ✅ |
| Display transcript | ✅ |
| Send transcript to LLM | ✅ GPT-4o-mini |
| Concise meeting summary | ✅ |
| Key decisions highlighted | ✅ |
| Action items generated | ✅ |
| Backend processing | ✅ FastAPI |
| Data storage | ✅ SQLite |
| LLM for summarization | ✅ |

---

## Design Decisions

1. **One API key** — Using OpenAI for both Whisper and GPT avoids multi-provider complexity, simplifies setup, and reduces failure points.

2. **`response_format: json_object`** — Enforces structured JSON output from GPT, eliminating markdown-wrapped responses.

3. **Discussion vs. Decision separation** — The prompt explicitly instructs the model to only classify something as a decision if it was explicitly confirmed, not merely discussed. This is the most important anti-hallucination measure.

4. **SQLite over PostgreSQL** — Zero-config, no external process, meets the storage requirement, and a recruiter can run the full app with a single command.

5. **Vanilla JS frontend** — No build step, no framework churn. A recruiter can open `app.js` and understand it immediately.

6. **Temp file + cleanup** — The Whisper SDK requires a real file handle, not raw bytes. We write to a temp file and delete it unconditionally in a `finally` block — no audio data leaks to disk.

---

## Limitations

- **Whisper 25 MB limit** — Large audio files need to be compressed before upload. Future: chunk-based transcription.
- **No speaker diarization** — The transcript is a single stream of text; speakers are not labelled.
- **SQLite** — Not suitable for concurrent multi-user production use. Adequate for this assignment scope.
- **GPT hallucination risk** — Mitigated by prompt engineering and the `Not specified` default, but LLMs can still occasionally invent details.

---

## Future Improvements

- Chunked audio processing for files > 25 MB
- Speaker diarization (identify who said what)
- PDF export with formatted report
- Webhook / Slack integration to post meeting summaries automatically
- Multi-language support (Whisper handles 57 languages natively)
