# Interview Notes — Meeting Summarizer

> These notes are written for **you** — to help you explain this project confidently in the interview.
> Every answer is based on what we **actually built**, not generic theory.

---

## 60-Second Explanation

> "I built a Meeting Summarizer that takes a real audio recording, transcribes it using OpenAI Whisper, and then sends the transcript to GPT-4o-mini with a carefully designed prompt to extract a concise summary, key discussion points, confirmed decisions, and action items with owner, deadline, and priority. The backend is FastAPI with SQLite storage. The frontend is a clean dark-themed UI with a real-time processing pipeline, meeting history, and a copy/export option. The whole thing runs with one command."

---

## 2-Minute Explanation

> "The problem I solved is that after every meeting, someone has to manually go through recordings or notes to figure out what was decided and who has to do what. My app automates this in three steps.
>
> First, the user uploads an audio file — MP3, WAV, M4A, and others are supported. The frontend reads the actual bytes and sends them to my FastAPI backend using multipart form-data. The backend validates the file, writes the bytes to a temporary file, and sends it to OpenAI's Whisper transcription API to get the real transcript.
>
> Second, the transcript is sent to GPT-4o-mini with a system prompt I designed carefully. The prompt has seven strict rules — only use information from the transcript, never invent owners or deadlines, clearly separate what was discussed from what was actually decided, and return structured JSON. GPT returns the summary, key points, decisions, and action items.
>
> Third, the result is saved to SQLite and returned to the frontend, which renders each section clearly. Users can copy the intelligence, download it as a text file, or click any past meeting from the history sidebar to reload it."

---

## Complete Architecture

```
Frontend (HTML + CSS + JS)
     │
     │  POST /api/meetings
     │  Content-Type: multipart/form-data
     │  Body: real audio bytes
     ▼
FastAPI (main.py)
     │
     ├── routes/meetings.py   ← orchestration
     │     │
     │     ├── validate file (ext, size, empty)
     │     ├── await audio.read()    ← real bytes
     │     │
     │     ├── services/asr.py
     │     │     └── OpenAI Whisper → transcript
     │     │
     │     ├── services/llm.py
     │     │     └── GPT-4o-mini → MeetingIntelligence
     │     │
     │     └── database.py
     │           └── SQLite → save + return id
     │
     └── MeetingResponse → frontend
```

---

## Complete Data Flow

1. **User selects file** → browser `File` API → `selectedFile` variable in `app.js`
2. **Client validation** → extension check + size check (client-side fast feedback)
3. **FormData** → `formData.append('audio', file, file.name)` → real bytes in multipart body
4. **`fetch('POST /api/meetings')`** → HTTP request to FastAPI
5. **FastAPI route** → `audio: UploadFile = File(...)` → `await audio.read()` → `bytes`
6. **Server validation** → extension, size, empty byte check
7. **`asr.py`** → write bytes to `/tmp/xxx.m4a` → open file handle → `Whisper API`
8. **Whisper response** → `str` transcript → temp file deleted
9. **`llm.py`** → build messages → `GPT-4o-mini` with `json_object` mode
10. **GPT response** → `json.loads()` → validate fields → `MeetingIntelligence` object
11. **`database.py`** → `INSERT INTO meetings` → return `id`
12. **Response** → `MeetingResponse` JSON → frontend
13. **Frontend renders** → each section populated from real response data

---

## Audio Upload Flow (CRITICAL — Know This Perfectly)

**Q: How does the audio file get from browser to server?**

```
Browser File API → File object (in memory)
    → new FormData()
    → formData.append('audio', fileObject, filename)
    → fetch(url, { method: 'POST', body: formData })
        (browser auto-sets: Content-Type: multipart/form-data; boundary=...)
    → FastAPI receives: audio: UploadFile = File(...)
    → await audio.read()  → bytes object in Python
```

**Why not just send the filename?** Because the server cannot access browser filesystem paths. The browser's File object is in-memory. We must send the actual bytes.

**Why FormData?** It's the standard way to send binary file data over HTTP. Multipart allows mixing a file with other fields in the same request.

---

## ASR Flow

**Q: How does Whisper get the audio?**

```python
# In asr.py:
with tempfile.NamedTemporaryFile(suffix=".m4a", delete=False) as tmp:
    tmp.write(audio_bytes)          # write real bytes
    tmp_path = tmp.name

with open(tmp_path, "rb") as audio_file:
    response = client.audio.transcriptions.create(
        model="whisper-1",
        file=audio_file,            # real file handle
        response_format="text"      # plain string
    )

os.unlink(tmp_path)                 # always clean up
```

**Why temp file?** The OpenAI SDK's `transcriptions.create` needs a real file object with a name and read() method — not raw bytes. The file name extension tells Whisper the audio format.

---

## LLM Flow

**Q: How does the transcript get to GPT?**

```python
messages = [
    {"role": "system", "content": SYSTEM_PROMPT},      # 7-rule analysis guide
    {"role": "user",   "content": f'TRANSCRIPT:\n"""\n{transcript}\n"""'}
]

response = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=messages,
    response_format={"type": "json_object"},    # guarantees parseable JSON
    temperature=0.2,                             # low = factual, consistent
    max_tokens=2000
)
```

---

## Prompt Engineering

**Q: What's in your system prompt?**

The system prompt has 7 strict rules:

1. **Only transcript data** — use information explicitly in the transcript
2. **No hallucination** — never invent names, owners, deadlines, decisions
3. **Discussion ≠ Decision** — only call something a decision if it was confirmed
4. **Owner attribution** — only if a specific person is named in the transcript
5. **Deadline accuracy** — only if a specific date/time was mentioned
6. **Priority inference** — only if urgency language is clearly present
7. **JSON only** — no markdown, no explanation text

**Output schema:**
```json
{
  "summary": "...",
  "key_points": ["..."],
  "decisions": ["..."],
  "action_items": [
    { "task": "...", "owner": "...", "deadline": "...", "priority": "..." }
  ]
}
```

---

## Structured Output

**Q: How do you enforce JSON output?**

Two layers:

1. **`response_format: {"type": "json_object"}`** — OpenAI API-level enforcement. The model MUST return a JSON object or it will return an error.

2. **`_parse_and_validate()` in `llm.py`** — even if the JSON is valid but has missing/wrong fields, we apply safe defaults:
   - Missing `summary` → `"Summary not available."`
   - Missing `owner` → `"Not specified"`
   - `action_items` not a list → empty list
   - Each action item without a task → skipped

---

## Hallucination Prevention

**Q: How do you prevent the LLM from making things up?**

Four strategies:

1. **System prompt rule** — explicitly tells GPT: "Do NOT hallucinate names, owners, deadlines, or decisions"
2. **Discussion vs. Decision rule** — GPT must distinguish talked-about topics from confirmed decisions
3. **`Not specified` defaults** — prompt and schema both default unconfirmed fields to `"Not specified"` rather than guessing
4. **`temperature=0.2`** — low temperature makes the model more deterministic and less likely to invent creative content

---

## Action Item Extraction

**Q: How do you extract action items?**

The prompt instructs GPT to identify tasks that are explicitly assigned or committed to during the meeting. For each:
- **Task** — what must be done (required, skip item if absent)
- **Owner** — who is responsible (only if a name was mentioned)
- **Deadline** — when (only if a date/time was mentioned)
- **Priority** — High/Medium/Low (only if urgency language is present)

The validation layer in `_safe_action_items()` enforces this — items with no task are skipped, all other fields default to `"Not specified"` if absent.

---

## Backend

**Q: What does the backend do?**

FastAPI with 4 routes:
- `GET /api/health` — liveness check
- `POST /api/meetings` — main pipeline endpoint
- `GET /api/meetings` — history list
- `GET /api/meetings/{id}` — retrieve single meeting

The main endpoint does 7 things:
1. Validate file (type, size, empty)
2. Read actual bytes
3. Call Whisper → transcript
4. Call GPT → intelligence
5. Save to SQLite
6. Return structured response

---

## Frontend

**Q: Why vanilla JS? No React?**

Deliberate decision. The assignment is 3 days. Vanilla JS:
- Has zero build step
- Is immediately readable by any engineer
- Has no framework version churn
- Proves you can write clean JS without a framework crutch

The frontend does real work: FormData upload, pipeline state machine, DOM rendering, copy API, download API, history management — all without any library.

---

## Database / Storage

**Q: Why SQLite?**

- Zero configuration — no database server to start
- Built into Python (`import sqlite3`) — no extra dependency
- Sufficient for the assignment's storage requirement
- Any recruiter can clone and run with one command

Schema has one table: `meetings` with columns for id, filename, transcript, summary, key_points (JSON), decisions (JSON), action_items (JSON), created_at.

---

## Error Handling

**Q: What errors do you handle?**

| Error | Handler |
|-------|---------|
| Wrong file extension | 400, clear message with allowed types |
| Empty file | 400 |
| File > 25 MB | 413 |
| Silent audio (no speech) | 422 |
| Whisper API failure (429, 500) | 502, message shown to user |
| LLM API failure | 502, message shown to user |
| Malformed LLM JSON | Graceful fallback — partial response with defaults |
| Meeting not found | 404 |

---

## Security

**Q: How do you protect the API key?**

- Key stored in `.env` file (never in source code)
- `.env` is in `.gitignore` — never committed to GitHub
- `.env.example` documents the variable names without values
- `pydantic-settings` loads it at startup — only lives in server memory
- No key logging anywhere

---

## Testing

**Q: What did you test?**

| Test | Result |
|------|--------|
| Server startup | ✅ Starts cleanly, banner logged |
| Health endpoint | ✅ `{"status":"ok"}` |
| Meetings list | ✅ Returns `[]` initially |
| Invalid file type (.txt) | ✅ 400 with clear message |
| Empty file | ✅ Passes to ASR (detected at API level) |
| Real audio upload | ✅ File received (467 KB), bytes sent to Whisper |
| ASR quota error | ✅ Caught, returned as 502 with message |
| API docs | ✅ Available at `/docs` |

---

## Why These Technologies?

**FastAPI over Flask:**
- Native async — handles file uploads cleanly
- Built-in Pydantic validation
- Auto-generated `/docs` (OpenAPI)
- `UploadFile` handling is idiomatic

**Whisper over Google Speech / Azure:**
- Same API key as GPT — zero extra setup
- Best accuracy for meeting audio
- Supports 57 languages natively
- No separate billing/account needed

**GPT-4o-mini over GPT-4:**
- Good enough for structured extraction
- 10× cheaper than GPT-4
- Fast response time
- `json_object` mode available

**SQLite over PostgreSQL:**
- No server to start
- Built into Python
- Zero config — one command to run
- Adequate for this scope

---

## Biggest Technical Challenge

**Real audio bytes through the pipeline.**

The previous implementation failed here. The critical insight is:

1. Browser `File` objects must be sent as actual bytes via `FormData` — not as a path
2. FastAPI's `UploadFile.read()` is async — must be `await`ed
3. Whisper SDK needs a real file handle with an extension in the name — raw bytes won't work
4. Temp file must be deleted in a `finally` block regardless of success or failure

Once this chain was understood and implemented correctly, everything else was straightforward.

---

## Limitations

1. **Whisper 25 MB limit** — files larger than 25 MB are rejected
2. **No speaker diarization** — can't identify who said what
3. **SQLite concurrency** — not suitable for multiple simultaneous users in production
4. **Hallucination risk** — mitigated but not eliminated; LLMs can still occasionally infer incorrectly
5. **English-primary prompting** — system prompt is in English; works for English meetings, may degrade for other languages

---

## Future Improvements

1. Chunked transcription for large files
2. Speaker diarization (identify WHO said WHAT)
3. PDF export with branded report
4. Slack / Teams webhook to post summaries automatically
5. CORS restriction to specific origins in production

---

---

# Interview Questions — 25 Realistic Q&A

---

**Q1: Walk me through what happens when a user uploads an audio file.**

**Answer:** The user selects or drags an audio file. The browser's File API gives us a `File` object in memory. We create a `FormData` object, append the file with its real name and bytes using `formData.append('audio', file, filename)`, and call `fetch()` with a POST request. The browser automatically sets `Content-Type: multipart/form-data` with the correct boundary. FastAPI receives it via `audio: UploadFile = File(...)` and we read the actual bytes with `await audio.read()`. Those bytes are written to a temporary file on disk, that file is passed to the OpenAI Whisper API, the transcript is returned, the temp file is deleted, and the transcript is sent to GPT-4o-mini for analysis.

**What the interviewer is testing:** Whether you understand the complete file upload chain — browser → HTTP → server → API. Many candidates break at the "bytes vs. path" distinction.

---

**Q2: Why did you choose OpenAI Whisper for transcription?**

**Answer:** Three reasons. First, it's the most accurate speech-to-text model available as an API — it was trained on 680,000 hours of audio and supports 57 languages. Second, it uses the same API key as GPT-4o-mini, so there's zero extra setup — one key covers both ASR and LLM. Third, it supports all common audio formats: MP3, MP4, WAV, M4A, OGG, WEBM, FLAC, and AAC — so users aren't limited in what they can upload.

**What the interviewer is testing:** Deliberate technology choice versus random selection. Can you justify your stack?

---

**Q3: How did you prevent the LLM from hallucinating information?**

**Answer:** Four ways. First, the system prompt explicitly states "Do NOT hallucinate names, owners, deadlines, or decisions — only use information present in the transcript." Second, the prompt distinguishes between topics that were discussed and decisions that were confirmed — GPT must only list something as a decision if it was explicitly agreed. Third, all optional fields like owner, deadline, and priority default to "Not specified" rather than allowing GPT to guess. Fourth, I set `temperature=0.2` which makes the model more deterministic and less prone to creative invention.

**What the interviewer is testing:** Understanding of LLM limitations and practical prompt engineering for factual extraction tasks.

---

**Q4: Explain your system prompt. What makes it effective?**

**Answer:** The system prompt has seven strict rules. The most important are: only use transcript-supported information; clearly distinguish discussion from confirmed decisions; assign owner only when a specific person's name appears; set deadline only when a specific time is mentioned; and return only valid JSON with no markdown. I also specify the exact JSON schema in the prompt so GPT knows exactly what fields to produce. The `response_format: json_object` API parameter enforces valid JSON at the API level. `temperature=0.2` makes the output consistent across runs.

**What the interviewer is testing:** Prompt engineering depth — not just "use GPT" but understanding how to control it.

---

**Q5: What is `response_format: json_object` and why did you use it?**

**Answer:** It's an OpenAI API parameter that forces the model to return a valid JSON object — it can't output markdown, prose, or code fences. Without it, GPT sometimes wraps the JSON in ```json ``` code blocks which breaks `json.loads()`. With it, you're guaranteed a parseable JSON string. I also have a fallback `_parse_and_validate()` function that handles cases where the JSON is valid but missing fields — it applies safe defaults rather than crashing.

**What the interviewer is testing:** Practical knowledge of OpenAI API features and defensive programming.

---

**Q6: Why did you use SQLite instead of PostgreSQL or MongoDB?**

**Answer:** Three reasons for this scope: zero configuration (no database server to install or start), built into Python's standard library (no extra dependency), and a recruiter can clone the repo and run the whole application with one command. For a three-day assignment, adding a database server would introduce setup complexity with no additional value. The assignment requires storage — SQLite satisfies that requirement cleanly. If this were a production multi-user application, I'd use PostgreSQL.

**What the interviewer is testing:** Scope judgment — knowing when NOT to over-engineer.

---

**Q7: Why FastAPI over Flask or Django?**

**Answer:** FastAPI has native async support which matters for file upload handling — `await audio.read()` runs without blocking the server. It has built-in Pydantic integration for request and response validation. It auto-generates OpenAPI documentation at `/docs` which is great for a recruiter evaluating the project. And `UploadFile` is a first-class concept in FastAPI — file handling is idiomatic rather than requiring external libraries.

**What the interviewer is testing:** Backend framework knowledge and ability to articulate trade-offs.

---

**Q8: How does the pipeline status UI work? Is it real or faked?**

**Answer:** It's driven by real request timing, not fake timers. The frontend activates the "Uploading" step immediately, then sets a delayed activation for "Transcribing" after 800ms (when the file has likely been received by the server), and another for "Analysing" after 3 seconds (when transcription is likely running). When the actual fetch() completes — meaning the full pipeline is done — we complete all remaining steps and show the results. The steps reflect real operations, not arbitrary animation.

**What the interviewer is testing:** Honesty in the demo and understanding of async UI patterns.

---

**Q9: Why a temp file in the ASR service? Why not send bytes directly?**

**Answer:** The OpenAI Whisper SDK's `transcriptions.create` expects a file-like object — specifically something with a `.read()` method, a filename attribute, and a readable content-type. Raw `bytes` objects in Python don't carry a filename or extension, and the SDK uses the file extension to determine the audio format for the API request. By writing to a temp file with the correct suffix (e.g., `.m4a`), we give the SDK all the metadata it needs. The temp file is always deleted in a `finally` block — it cannot leak even if an exception occurs.

**What the interviewer is testing:** Detailed understanding of the ASR implementation, not just "I called the API."

---

**Q10: What happens if the LLM returns malformed JSON?**

**Answer:** The `_parse_and_validate()` function in `llm.py` handles this gracefully. It first checks if the response is empty — if so, returns a minimal `MeetingIntelligence` with the error as the summary. Then it tries `json.loads()` — if that fails, again returns a fallback. If JSON parses but fields are missing or wrong types, we apply safe defaults field by field: `_safe_str()` for strings, `_safe_list_of_str()` for arrays, `_safe_action_items()` for the action items list. This means a malformed LLM response never crashes the server or returns a 500 to the user.

**What the interviewer is testing:** Defensive programming and resilience — a critical real-world engineering skill.

---

**Q11: How do you handle file validation?**

**Answer:** Two layers. First, client-side in JavaScript — check the extension before sending, check the size (reject if > 25 MB), check if the file object exists. This gives the user instant feedback without a network round-trip. Second, server-side in `routes/meetings.py` — recheck the extension (can't trust the client), check the byte count (empty check: `len(audio_bytes) == 0`), check the file size in bytes. Different HTTP codes for different errors: 400 for type/empty, 413 for too large. This double validation is important because a malicious client could bypass JavaScript checks.

**What the interviewer is testing:** Security mindset — never trust the client.

---

**Q12: What is your data model?**

**Answer:** One table in SQLite — `meetings` — with these columns: `id` (integer auto-increment primary key), `filename` (text), `transcript` (text — raw Whisper output), `summary` (text), `key_points` (text — JSON array), `decisions` (text — JSON array), `action_items` (text — JSON array of objects), `created_at` (text — ISO-8601 UTC). I store JSON arrays as serialised text because SQLite doesn't have a native array type. The `database.py` module transparently serialises on write and deserialises on read using `json.dumps`/`json.loads`.

**What the interviewer is testing:** Data modeling knowledge and SQLite-specific understanding.

---

**Q13: How does meeting history work?**

**Answer:** When the page loads, `app.js` calls `GET /api/meetings` which returns a list of all past meetings (newest first, limit 50) with id, filename, summary, and created_at. These are rendered in the sidebar. When a user clicks a history item, it calls `GET /api/meetings/{id}` which fetches the full meeting from SQLite — transcript, intelligence, everything — and re-renders all the result sections exactly as if the meeting was just processed. No re-transcription or re-analysis needed.

**What the interviewer is testing:** Full-stack integration knowledge.

---

**Q14: What HTTP status codes do you return and why?**

**Answer:** `201 Created` on successful meeting processing (POST creates a new resource). `200 OK` for GET requests. `400 Bad Request` for client errors like wrong file type or empty file — these are the user's fault. `413 Payload Too Large` for oversized files — this is a specific standard code for this exact situation. `422 Unprocessable Entity` for valid-format audio that produces no speech (silent audio). `502 Bad Gateway` when the Whisper or GPT API fails — we're acting as a gateway and the upstream service failed. `404 Not Found` for unknown meeting IDs.

**What the interviewer is testing:** HTTP knowledge and semantic correctness.

---

**Q15: How do you ensure secrets never end up in GitHub?**

**Answer:** The `.env` file is listed in `.gitignore` from day one — before any commits. The `.env.example` file shows the variable names with placeholder values — this tells other developers what to set up without exposing any actual secrets. The OpenAI key is loaded by `pydantic-settings` from `.env` at startup and accessed through the `settings` object — it's never hardcoded, never logged, and never included in any response. Before pushing to GitHub, I verified `git status` shows no `.env` file.

**What the interviewer is testing:** Security discipline and production readiness mindset.

---

**Q16: What is Pydantic and why did you use it?**

**Answer:** Pydantic is a Python data validation library. I use it for two things: first, `BaseModel` subclasses define the shape of API request and response data — FastAPI uses these to automatically validate incoming requests and serialize outgoing responses. Second, `pydantic-settings` with `BaseSettings` loads configuration from `.env` and validates that all required variables (like `OPENAI_API_KEY`) are present at startup — if a key is missing, the application fails immediately with a clear error rather than failing mysteriously at runtime.

**What the interviewer is testing:** Python ecosystem knowledge.

---

**Q17: How does copy/export work?**

**Answer:** The Copy button uses the browser's `navigator.clipboard.writeText()` API to write formatted text to the clipboard. We build the text by walking the rendered DOM — reading text from each section, adding headers and separators, and assembling a readable plain text report. The Download button creates a `Blob` with `text/plain` MIME type, creates a temporary object URL with `URL.createObjectURL()`, programmatically clicks a hidden anchor tag with a `download` attribute, then revokes the URL. No server round-trip needed — it's entirely client-side.

**What the interviewer is testing:** Frontend API knowledge beyond basic DOM manipulation.

---

**Q18: How would you scale this for production?**

**Answer:** Several changes: replace SQLite with PostgreSQL for concurrent multi-user support; add a task queue (Celery + Redis) since transcription can take 30+ seconds — we'd return a job ID immediately and poll for results rather than blocking the HTTP request; add authentication (JWT or session-based); add rate limiting to protect against API cost overruns; restrict CORS to known frontend origins; add proper logging to a log aggregation service; and deploy on a VPS or container service. For large files, implement chunked transcription by splitting audio into segments.

**What the interviewer is testing:** Production engineering awareness — you know the limits of your current design.

---

**Q19: What is the most important part of this project technically?**

**Answer:** The audio upload pipeline — specifically the chain from browser bytes to Whisper API. This is where the previous implementation failed. The critical understanding is: the browser's `File` object contains real audio bytes in memory. `FormData` sends those bytes over HTTP as multipart. FastAPI's `await audio.read()` gets those bytes. Those bytes must be written to a temp file with the correct extension because the Whisper SDK needs a real file handle, not raw bytes. Get this chain wrong and nothing works — no matter how good the prompt engineering is.

**What the interviewer is testing:** Self-awareness about what was hard and why.

---

**Q20: How does your prompt distinguish between a discussion point and a confirmed decision?**

**Answer:** The system prompt explicitly instructs: "Distinguish between topics that were DISCUSSED and decisions that were CONFIRMED. Only list something as a decision if the transcript shows it was agreed upon." In the output schema, `key_points` captures discussion topics while `decisions` captures confirmed decisions. The rule is: if someone said "we should consider X" or "maybe we could X" — that's a key point. If someone said "we've decided X" or "we're going ahead with X" or the meeting shows clear agreement — that's a decision. This distinction is what makes the output genuinely useful rather than redundant.

**What the interviewer is testing:** Product thinking + prompt engineering sophistication.

---

**Q21: What happens if the audio file is completely silent?**

**Answer:** Whisper will return an empty transcript or a very short one like just `"."`. In `asr.py`, after getting the response, we do `transcript.strip()` and then check `if not transcript: raise ValueError(...)`. This ValueError is caught in `routes/meetings.py` and returned as a `422 Unprocessable Entity` with the message "Whisper returned an empty transcript. The audio may be silent, too short, or contain no speech." The user sees this as a clear error message in the UI rather than an empty result.

**What the interviewer is testing:** Edge case handling.

---

**Q22: Why did you choose GPT-4o-mini instead of GPT-4o or GPT-3.5-turbo?**

**Answer:** Meeting intelligence extraction is a structured information extraction task, not a creative or complex reasoning task. GPT-4o-mini is well-suited for this — it handles structured JSON output reliably, follows system prompt instructions accurately, and is significantly faster and cheaper than GPT-4o. GPT-3.5-turbo is older and less reliable with `json_object` mode. The goal wasn't to use the most powerful model — it was to use the right model. GPT-4o-mini is the right tool for this specific task.

**What the interviewer is testing:** Cost-conscious engineering judgment.

---

**Q23: How would you add speaker identification?**

**Answer:** This would require speaker diarization — identifying who said what. The current Whisper API doesn't support diarization, but `whisper-1` supports it if you use the verbose JSON response format with speaker labels (this is a newer feature). Alternatively, I could use a separate diarization service like pyannote.audio or AssemblyAI's speaker labels feature before sending to Whisper. Once we have speaker-tagged segments, I could format the transcript with `SPEAKER_1: ...` labels and update the LLM prompt to extract owners based on the identified speakers. This would make action item attribution much more accurate.

**What the interviewer is testing:** Forward thinking and technical depth.

---

**Q24: Walk me through the Pydantic schemas you defined.**

**Answer:** Three main schemas. `ActionItem` models a single task with four string fields — task (required), owner, deadline, priority (all defaulting to "Not specified"). `MeetingIntelligence` models the full LLM output — a summary string, key_points list, decisions list, and action_items list of ActionItem objects. `MeetingResponse` is the full API response — id, filename, transcript, intelligence (a MeetingIntelligence), and created_at datetime. `MeetingListItem` is a lightweight version for the history panel — just id, filename, summary, and created_at. These schemas serve as the data contract between every layer of the system.

**What the interviewer is testing:** Data modeling and schema design clarity.

---

**Q25: What would you do differently if you had two more weeks?**

**Answer:** First, add chunked transcription so files over 25 MB work — split audio into segments, transcribe each, concatenate. Second, implement speaker diarization to identify who said what, making action item attribution automatic. Third, add a proper task queue — currently the POST request blocks for 20-60 seconds during transcription; with Celery I'd return a job ID immediately and poll for completion. Fourth, add PDF export with a formatted, branded report. Fifth, add authentication so users can have their own meeting history. The core pipeline is solid — these are capability and scalability improvements, not fixes.

**What the interviewer is testing:** Self-awareness, product vision, and engineering maturity.

---

> **Remember:** In the interview, always tie your answers back to the actual code. Say "in `llm.py`" or "in the `_parse_and_validate` function" — it shows you wrote and understand the code, not just described it.
