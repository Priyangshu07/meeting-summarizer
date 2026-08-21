# Architecture — Meeting Summarizer

## Overview

Meeting Summarizer is a single-server web application. The FastAPI backend serves both the REST API and the frontend static files, so the entire application runs on one port with one command.

---

## System Diagram

```mermaid
graph TD
    A[User Browser] -->|drag & drop / click| B[Frontend\nHTML + CSS + JS]
    B -->|POST /api/meetings\nmultipart/form-data\nreal audio bytes| C[FastAPI Backend]
    C -->|validate: type, size, empty| D{Valid?}
    D -->|No| E[Error Response\n400 / 413 / 422]
    D -->|Yes| F[asr.py\nWhisper Service]
    F -->|audio bytes → temp file\nreal file handle| G[OpenAI Whisper API\nwhisper-1]
    G -->|real transcript text| H[llm.py\nMeeting Intelligence]
    H -->|transcript + system prompt| I[OpenAI GPT-4o-mini\njson_object mode]
    I -->|structured JSON| J[Response Validator\n_parse_and_validate]
    J -->|MeetingIntelligence object| K[database.py\nSQLite]
    K -->|meeting_id| L[MeetingResponse]
    L -->|JSON response| B
    B -->|render| M[Summary / Key Points\nDecisions / Actions\nTranscript]

    E --> B
```

---

## Component Breakdown

### Frontend (`frontend/`)

| File | Responsibility |
|------|---------------|
| `index.html` | Semantic HTML structure, ARIA roles, all section containers |
| `style.css` | Dark glassmorphism design system, responsive layout, animations |
| `app.js` | File selection, drag-and-drop, FormData upload, pipeline UI, rendering |

**Key frontend decisions:**
- `FormData` with `multipart/form-data` ensures actual audio bytes are sent — no filename-only tricks
- No frontend framework — zero build step, maximum readability
- Pipeline steps are driven by real request timing, not fake `setTimeout`

---

### Backend (`backend/`)

```
backend/
├── main.py          ← FastAPI app, CORS, static files, startup
├── config.py        ← Pydantic Settings — all config from .env
├── database.py      ← sqlite3 — init, save, list, get
├── models/
│   └── schemas.py   ← Pydantic models: ActionItem, MeetingIntelligence, etc.
├── routes/
│   └── meetings.py  ← POST /api/meetings, GET /api/meetings, GET /api/meetings/{id}
└── services/
    ├── asr.py       ← Whisper ASR
    └── llm.py       ← GPT-4o-mini meeting analysis
```

**Responsibility separation:**
- **Routes** — HTTP concerns: validate, orchestrate, respond
- **Services** — Business logic: actual API calls
- **Database** — Persistence only
- **Schemas** — Data contracts only

---

### Audio Upload Flow

```
User selects file (browser File API)
    ↓
Client-side validation (extension, size, empty)
    ↓
new FormData() → formData.append('audio', file, filename)
    ↓
fetch('POST /api/meetings', { body: formData })
    — Content-Type: multipart/form-data (set automatically by browser with boundary)
    ↓
FastAPI: audio: UploadFile = File(...)
    ↓
audio_bytes = await audio.read()   ← real bytes in memory
    ↓
Validation: extension, size, empty
    ↓
asr.py receives bytes + filename
```

---

### ASR Flow (Whisper)

```
receive(audio_bytes: bytes, filename: str)
    ↓
suffix = Path(filename).suffix      ← preserve extension for Whisper format detection
    ↓
tempfile.NamedTemporaryFile(suffix=suffix)
    → write(audio_bytes)            ← write real bytes to real temp file
    ↓
open(tmp_path, 'rb') as audio_file  ← real file handle
    ↓
client.audio.transcriptions.create(
    model="whisper-1",
    file=audio_file,
    response_format="text"          ← plain string, no timestamps
)
    ↓
transcript: str                     ← real transcript from Whisper
    ↓
os.unlink(tmp_path)                 ← always cleanup in finally block
```

**Why temp file?** The OpenAI SDK requires a real file-like object with `.read()`. Raw bytes objects don't have the metadata (filename, MIME type) that the SDK uses to set the multipart Content-Disposition headers correctly.

---

### LLM Flow (GPT-4o-mini)

```
receive(transcript: str)
    ↓
Build messages:
  system: SYSTEM_PROMPT (1427 chars — strict rules + output schema)
  user:   transcript wrapped in template
    ↓
client.chat.completions.create(
    model="gpt-4o-mini",
    response_format={"type": "json_object"},   ← forces valid JSON
    temperature=0.2,                           ← low = consistent, factual
    max_tokens=2000
)
    ↓
raw JSON string
    ↓
_parse_and_validate(raw):
    json.loads() → dict
    _safe_str(), _safe_list_of_str(), _safe_action_items()
    ↓
MeetingIntelligence(validated pydantic object)
```

---

### Prompt Engineering

The system prompt contains **7 strict rules**:

1. Only use information from the transcript
2. Do NOT hallucinate names, owners, deadlines, or decisions
3. Distinguish DISCUSSED topics from CONFIRMED decisions
4. Assign owner only if a specific person is named
5. Set deadline only if a specific date/time is mentioned
6. Infer priority (High/Medium/Low) only when clearly indicated
7. Return ONLY valid JSON — no markdown wrapper

**Why `temperature=0.2`?** Meeting analysis is a factual extraction task, not a creative one. Lower temperature = more deterministic, consistent, less likely to invent information.

**Why `response_format: json_object`?** This mode guarantees the model produces a parseable JSON object. Without it, GPT sometimes wraps the JSON in markdown code fences.

---

### Storage Schema

```sql
CREATE TABLE meetings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    filename     TEXT    NOT NULL,
    transcript   TEXT    NOT NULL,
    summary      TEXT    NOT NULL,
    key_points   TEXT    NOT NULL DEFAULT '[]',   -- JSON array
    decisions    TEXT    NOT NULL DEFAULT '[]',   -- JSON array
    action_items TEXT    NOT NULL DEFAULT '[]',   -- JSON array of objects
    created_at   TEXT    NOT NULL                 -- ISO-8601 UTC
);
```

JSON arrays are serialised/deserialised by `database.py` transparently. Callers always receive native Python lists.

---

### API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/health` | Liveness check |
| `POST` | `/api/meetings` | Process new meeting (upload audio) |
| `GET` | `/api/meetings` | List all past meetings |
| `GET` | `/api/meetings/{id}` | Retrieve a specific meeting |
| `GET` | `/` | Serve frontend `index.html` |
| `GET` | `/docs` | FastAPI auto-generated API docs |

---

### Error Handling

| Scenario | HTTP Code | Handler |
|----------|-----------|---------|
| Wrong file extension | 400 | routes/meetings.py |
| Empty file | 400 | routes/meetings.py |
| File too large (>25 MB) | 413 | routes/meetings.py |
| Silent / no-speech audio | 422 | asr.py → ValueError |
| Whisper API failure | 502 | asr.py → RuntimeError |
| LLM API failure | 502 | llm.py → RuntimeError |
| Malformed LLM JSON | graceful | llm.py → fallback object |
| Meeting not found | 404 | routes/meetings.py |

---

### Security

- API keys loaded from `.env` — never in source code
- `.env` excluded from git via `.gitignore`
- No audio files committed (uploads directory excluded)
- No database file committed (`*.db` excluded)
- CORS configured (currently `*` for development)
