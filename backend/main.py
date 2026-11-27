# FastAPI

import time
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import chain
import config
import db
import history
from guard import UnsafeSQLError, validate
from llm import default_model, get_llm, list_models

app = FastAPI(title="SQL AI Assistant")


class Previous(BaseModel):
    question: str
    sql: str


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    model: Optional[str] = None
    previous: Optional[Previous] = None
    max_rows: int = Field(200, ge=1)


class RunRequest(BaseModel):
    sql: str = Field(min_length=1, max_length=20000)
    max_rows: int = Field(200, ge=1)


class ExplainRequest(BaseModel):
    sql: str = Field(min_length=1, max_length=20000)
    model: Optional[str] = None


def _execute(sql: str, max_rows: int):
    max_rows = min(max_rows, config.MAX_ROWS)
    safe = validate(sql, config.DB_NAME, max_rows)
    start = time.perf_counter()
    columns, rows, truncated = db.run_select(safe, max_rows)
    ms = round((time.perf_counter() - start) * 1000)
    return {"sql": safe, "columns": columns, "rows": rows, "truncated": truncated, "ms": ms}


def _message(e: Exception) -> str:
    # pymysql errors carry (code, message)
    return str(e.args[1]) if len(getattr(e, "args", ())) == 2 else str(e)


@app.get("/health")
def health():
    status = {"database": False, "ollama": False, "models": [], "model": None, "name": config.DB_NAME}
    try:
        db.run_select("SELECT 1", 1)
        status["database"] = True
    except Exception as e:
        status["database_error"] = _message(e)
    try:
        status["models"] = list_models()
        status["model"] = default_model(status["models"])
        status["ollama"] = True
    except Exception as e:
        status["ollama_error"] = str(e)
    status["configured_model"] = config.OLLAMA_MODEL
    return status


@app.get("/schema")
def schema(refresh: bool = False):
    if refresh:
        db.get_schema.cache_clear()
    try:
        return db.get_schema()
    except Exception as e:
        raise HTTPException(503, _message(e))


@app.get("/profile/{table}")
def profile(table: str):
    try:
        return db.profile(table)
    except KeyError:
        raise HTTPException(404, "Unknown table")
    except Exception as e:
        raise HTTPException(503, _message(e))


@app.post("/ask")
def ask(req: AskRequest):
    sql, repaired = "", False
    try:
        llm, model = get_llm(req.model)
        previous = req.previous.model_dump() if req.previous else None
        sql = chain.generate_sql(llm, req.question, previous)
        try:
            result = _execute(sql, req.max_rows)
        except UnsafeSQLError as e:
            if not str(e).startswith("Could not parse"):
                raise  # never ask the model to work around a safety block
            sql, repaired = chain.repair_sql(llm, req.question, sql, str(e)), True
            result = _execute(sql, req.max_rows)
        except Exception as e:
            sql, repaired = chain.repair_sql(llm, req.question, sql, _message(e)), True
            result = _execute(sql, req.max_rows)
    except Exception as e:
        history.add(req.question, sql, error=_message(e))
        return {"error": _message(e), "sql": sql}
    entry = history.add(req.question, result["sql"], len(result["rows"]), result["ms"])
    return {**result, "id": entry, "model": model, "repaired": repaired, "question": req.question}


@app.post("/run")
def run(req: RunRequest):
    try:
        result = _execute(req.sql, req.max_rows)
    except Exception as e:
        return {"error": _message(e), "sql": req.sql}
    entry = history.add("(manual SQL)", result["sql"], len(result["rows"]), result["ms"])
    return {**result, "id": entry}


@app.post("/explain")
def explain(req: ExplainRequest):
    try:
        llm, _ = get_llm(req.model)
        return {"explanation": chain.explain_sql(llm, req.sql)}
    except Exception as e:
        return {"error": str(e)}


@app.get("/history")
def get_history(favorites: bool = False, search: str = ""):
    return history.list_entries(favorites=favorites, search=search)


@app.post("/history/{entry_id}/favorite")
def favorite(entry_id: int):
    history.toggle_favorite(entry_id)
    return {"ok": True}


@app.delete("/history")
def clear_history():
    history.clear()
    return {"ok": True}
