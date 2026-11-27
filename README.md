# SQL AI Assistant

Ask questions in plain English; a local Ollama model writes MySQL, and the app runs it read-only.

## Features
- Natural-language questions, with follow-up mode and one automatic retry on failed SQL
- SQL editor, plain-English explanations, charts, CSV/JSON export
- Table dashboard, schema explorer, searchable history with favorites
- Model picker and row limit

## Setup
    python3 -m venv venv
    venv/bin/pip install -r requirements.txt
    ollama pull qwen2.5:7b      # about 4.7 GB; any installed model also works

Create `.env`:

    DB_USER=...
    DB_PASSWORD=...
    DB_HOST=localhost
    DB_NAME=practice_db

Optional: `OLLAMA_MODEL`, `OLLAMA_URL`, `LLM_TIMEOUT`, `QUERY_TIMEOUT_MS`, `MAX_ROWS`.

## Run
    ./run.sh

UI: http://127.0.0.1:8501 · API docs: http://127.0.0.1:8001/docs
Ports can be changed with `BACKEND_PORT` and `FRONTEND_PORT`.

## Safety
Only a single SELECT on the configured database is executed, inside a read-only transaction
with a timeout. As a second line of defence, connect with a MySQL user that only has SELECT:

    CREATE USER 'sqlapp'@'localhost' IDENTIFIED BY '<password>';
    GRANT SELECT ON practice_db.* TO 'sqlapp'@'localhost';

## Tests
    venv/bin/python -m unittest discover tests
