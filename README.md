# ReqPilot

Turns client meeting transcripts into verified requirements, user stories and acceptance criteria.
Every item the AI writes must quote the transcript line it came from, and the server checks that quote exists.

Work in progress: built step by step.

## Run locally

```
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe -m pytest
venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open http://localhost:8000/docs
