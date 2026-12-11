# ReqPilot ✈️

[![tests](https://github.com/Hirthesh-R/reqpilot/actions/workflows/tests.yml/badge.svg)](https://github.com/Hirthesh-R/reqpilot/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-SQLAlchemy%202-009688)
![Gemini](https://img.shields.io/badge/AI-Google%20Gemini-8E75B2)

**Paste a client meeting transcript. Get requirements, user stories and acceptance criteria where every item is backed by a quote the server has checked against the transcript.**

![ReqPilot after extracting a clinic booking meeting](docs/screenshots/2-extraction.png)

---

## The problem

After a requirements meeting, a business analyst spends hours turning notes into requirements and user stories. AI can draft them in seconds, but it has one dangerous habit: it **invents** things the client never said, and it **quietly drops** things the client did say (a deadline, a limit, a budget). A made-up requirement that reaches the development team costs far more than the time saved.

## The idea

ReqPilot lets the AI do the drafting but **never trusts it blindly**:

1. **Every item must cite evidence.** The AI has to return, for each requirement or story, the transcript line number and the exact words it came from.
2. **The server checks every quote.** Code, not AI, looks the quote up in the stored transcript. If it is not there, the item is marked **UNVERIFIED**, so an invented requirement can't pass as real.
3. **The server looks for what the AI missed.** A coverage check scans the transcript for sentences that sound like requirements ("must", "need", "before", "budget", numbers and durations) and flags any that no item covers.
4. **A human signs off.** The analyst approves, rejects or edits each item. Only approved items are exported by default.

## Features

| | |
|---|---|
| **Evidence-verified extraction** | Gemini returns structured JSON (functional / non-functional / constraint requirements with MoSCoW priority, user stories with Given/When/Then criteria, open questions, out-of-scope items). Each quote is checked: `VERIFIED`, `RELOCATED` (found on a different line) or `NOT_FOUND`. |
| **Two-way traceability** | Click an item to highlight its exact quote in the transcript. Click a transcript line to see every item that came from it. |
| **Quality checks** | Rule-based warnings for vague words ("fast", "easy", "user-friendly"), requirements that bundle several needs into one, stories without a benefit, and stories with too few or vague acceptance criteria. |
| **"Possibly missed" check** | Requirement-like sentences in the transcript that no item covers are listed, so the analyst can add them. |
| **Review workflow** | Approve, reject and edit inline, filter by type or "Needs attention", track progress with the review ring. Re-running extraction asks for a second click before it replaces your reviews. |
| **Export** | **Jira CSV** (one Epic, requirements as Tasks and stories as Stories under it, MoSCoW mapped to priority), a **Word** requirements document with a traceability matrix, and **Markdown**. |

## Screenshots

| New meeting | AI scanning the meeting |
|---|---|
| ![New meeting form](docs/screenshots/1-new-meeting.png) | ![Radar animation while Gemini extracts](docs/screenshots/2b-scanning.png) |

| Traceability: item ↔ exact quote | Review: approve, reject, edit |
|---|---|
| ![Clicking an item highlights its quote](docs/screenshots/3-traceability.png) | ![Approved and rejected items](docs/screenshots/4-review.png) |

| Export menu | Exported Word document |
|---|---|
| ![Export menu](docs/screenshots/5-export.png) | ![Word requirements document](docs/screenshots/6-word-export.png) |

## What the checks caught

On the first live run against the sample clinic meeting, every quote verified, but the coverage check flagged **6 transcript sentences as possibly missed**. They included the 15-minute and 30-minute appointment lengths and the "before Pongal, limited budget" constraint. A reviewer reading only the AI's list would never have known they were gone.

I fixed the cause rather than the symptom. I tightened the prompt to capture every number, duration, limit, deadline and budget as its own item, and fixed story grammar on the server side. After re-running, the same check reported **0 possibly missed**, with every quote verified. AI output still varies from run to run, which is exactly why the check stays on for every extraction.

## How it works

```
Transcript text
   │  parse: strip timestamps, detect "Name:" speakers, number the lines
   ▼
Meeting + numbered lines  (SQLite)
   │  prompt with lines as  L<n> [speaker]: text   ·  temperature 0  ·  JSON schema = Pydantic model
   ▼
Gemini  ──(fallback to next model on error/timeout)──►  structured Extraction
   │
   ├─ verify.py    each quote → VERIFIED / RELOCATED / NOT_FOUND;  each item → VERIFIED / PARTIAL / UNVERIFIED
   ├─ quality.py   vague terms, non-atomic requirements, weak stories
   └─ coverage.py  requirement-like sentences nobody covered
   ▼
Review UI (approve / reject / edit)  ──►  Export: Jira CSV · Word · Markdown
```

## Design decisions

| Decision | Why |
|---|---|
| **Verify evidence in code, not by asking the AI** | The AI can't be the judge of its own answer. A plain string check against the stored transcript is deterministic, cheap and testable. |
| **Structured output (`response_schema` = Pydantic model), temperature 0** | The reply is validated JSON with a fixed shape, so there's no fragile text parsing. Temperature 0 makes runs as repeatable as possible. |
| **Transcript fenced and numbered (`L12 [Speaker]: …`)** | Line numbers make citations checkable. The fence tells the model the transcript is data, not instructions. |
| **Model fallback list + timeout** | If one model is overloaded or slow, the next is tried. If all fail, the API returns a clear 503 and saved meetings are untouched. |
| **Rule-based quality and coverage checks** | Explainable: every warning names the exact rule that fired. No second AI call, no extra cost. |
| **Approved-only export by default** | Nothing reaches Jira or a client document without a human decision. Unverified items are labelled if you export everything. |
| **FastAPI + SQLAlchemy 2 + SQLite** | Typed request/response models, automatic API docs at `/docs`, zero-setup database. The ORM layer means moving to PostgreSQL is a connection-string change. |
| **Word file written as raw OOXML** | A `.docx` is a zip of XML. Writing the few parts Word needs avoids a heavy dependency, and the tests parse the XML to prove it's valid. |
| **Fake extractor in tests** | The AI is behind an interface, so 61 tests run in about a second with no API key and no network, in CI too. |

## API

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/meetings` | Save a meeting and its transcript |
| `GET` | `/api/meetings`, `/api/meetings/{id}` | List meetings / meeting with numbered lines |
| `DELETE` | `/api/meetings/{id}` | Delete a meeting |
| `POST` | `/api/meetings/{id}/extract` | Run Gemini extraction + verification (replaces the previous run) |
| `GET` | `/api/meetings/{id}/extraction` | Items with verification, quality issues, possibly-missed list and summary |
| `PATCH` | `/api/items/{id}` | Approve / reject / edit an item |
| `GET` | `/api/meetings/{id}/export/jira.csv` | Jira import file (`?include=approved\|all`) |
| `GET` | `/api/meetings/{id}/export/requirements.docx` | Word requirements document |
| `GET` | `/api/meetings/{id}/export/requirements.md` | Markdown requirements document |
| `GET` | `/api/samples/clinic` | Sample clinic meeting transcript |

Interactive docs: `http://localhost:8000/docs`

## Run locally (Windows)

```powershell
git clone https://github.com/Hirthesh-R/reqpilot.git
cd reqpilot
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt

# Gemini key: get one free at Google AI Studio, then EITHER
setx GEMINI_API_KEY "your-key"      # and open a new terminal
# OR copy .env.example to .env and put the key there (.env is git-ignored)

venv\Scripts\python.exe -m pytest -q                       # 61 tests, no key needed
venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open **http://localhost:8000**, click **New meeting → Load clinic sample → Save**, then **Extract with Gemini**.

## Tests

61 pytest tests, run on every push by GitHub Actions. They use an in-memory SQLite database and a fake AI extractor, so they need no API key or network. They cover:

- transcript parsing (timestamps, speakers, continuation lines)
- evidence verification, including a made-up "UPI payment" requirement that must come back **UNVERIFIED**
- quality rules and the coverage check
- the review API
- the Gemini prompt (numbered, fenced transcript), response parsing and the missing-key error
- all three exports (CSV structure, approved-only filtering, Markdown sections, valid `.docx` XML)

## Project structure

```
app/
  main.py               FastAPI app, routers, static UI
  config.py  db.py  models.py  schemas.py
  transcript.py         transcript parser
  ai/contract.py        Pydantic extraction schema + extractor interface
  ai/gemini.py          prompt, structured output, model fallback
  verify.py             evidence verification
  quality.py            requirement / story quality rules
  coverage.py           "possibly missed" check
  export.py             Jira CSV, Markdown, Word (.docx)
  routers_*.py          API endpoints
  static/               UI (HTML, CSS, vanilla JS)
samples/                clinic booking meeting transcript
tests/                  61 pytest tests
.github/workflows/      CI
```

## Limitations and future scope

- Text transcripts only. **Next:** upload audio and transcribe it (e.g. Whisper) before extraction.
- Single user, no login. **Next:** accounts and per-team projects.
- Exports are files. **Next:** push stories straight into Jira through its REST API.
- Coverage check is keyword-based. **Next:** semantic similarity to catch paraphrased requirements.
- Compare two meetings with the same client to show what changed.

---

Built by **Hirthesh R** · [GitHub](https://github.com/Hirthesh-R) · [LinkedIn](https://www.linkedin.com/in/hirthesh-r-ab47a330b)
