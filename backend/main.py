# FastAPI

import re
from datetime import date
from fastapi import FastAPI
from chain import get_chain

app = FastAPI()

def extract_columns(sql: str):
    try:
        match = re.search(r'SELECT\s+(.*?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
        if not match:
            return []
        cols_str = match.group(1)
        cols = [c.strip().split('.')[-1].split(' ')[-1].strip('`') for c in cols_str.split(',')]
        return cols if cols != ['*'] else []
    except:
        return []

def parse_db_result(db_result: str):
    """Safely eval result string that may contain datetime.date objects."""
    try:
        return eval(db_result, {"datetime": __import__("datetime"), "date": date})
    except:
        return []

@app.get("/query")
def query(q: str):
    try:
        chain = get_chain()
        result = chain.invoke({"query": q})
        steps = result["intermediate_steps"]
        sql = steps[1]

        db_result = None
        for step in steps[2:]:
            if isinstance(step, (str, list)) and step != sql:
                db_result = step
                break
        if db_result is None:
            db_result = result.get("result", "")

        columns = extract_columns(sql)

        if isinstance(db_result, str):
            rows = parse_db_result(db_result)
        elif isinstance(db_result, list):
            rows = db_result
        else:
            rows = []

        if isinstance(rows, list) and len(rows) > 0:
            if columns and len(columns) == len(rows[0]):
                records = [dict(zip(columns, [str(v) if isinstance(v, date) else v for v in row])) for row in rows]
            else:
                records = [dict(enumerate([str(v) if isinstance(v, date) else v for v in row])) for row in rows]
        else:
            records = []

        return {"sql": sql, "result": records}
    except Exception as e:
        return {"error": str(e)}
