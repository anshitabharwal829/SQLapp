# Core logic: question -> SQL, repair, and explanation

import re
from langchain_core.prompts import PromptTemplate

from db import schema_as_text

SQL_PROMPT = PromptTemplate.from_template("""You are an expert MySQL 8 assistant. Convert the question into one valid MySQL SELECT query.

Output ONLY the SQL query. No explanations, no markdown.

Rules:
- Only SELECT queries (WITH ... SELECT is fine)
- Use only the tables and columns listed below, spelled exactly as shown
- Add LIMIT 10 when listing rows, unless the question asks for another number
- Do not add LIMIT to COUNT, AVG, SUM, MIN, MAX or GROUP BY summaries
- Add a WHERE condition only if the question asks for one
- "In year Y": YEAR(date_column) = Y
- "Last N months": date_column >= DATE_SUB(CURDATE(), INTERVAL N MONTH)
- "Above average": column > (SELECT AVG(column) FROM table)
- "Top N per group": use ROW_NUMBER() in a subquery, as in the last example

Examples (they use other tables; use only the schema given further below):
Question: How many orders were placed in 2023?
SQLQuery: SELECT COUNT(*) AS total FROM orders WHERE YEAR(order_date) = 2023
Question: Total amount per city
SQLQuery: SELECT city, SUM(amount) AS total FROM orders GROUP BY city
Question: Top 3 products in each category by price
SQLQuery: SELECT category, name, price FROM (SELECT category, name, price, ROW_NUMBER() OVER (PARTITION BY category ORDER BY price DESC) AS rn FROM products) ranked WHERE rn <= 3 ORDER BY category, price DESC

Database schema:
{schema}
{history}
Question: {question}
SQLQuery:""")

REPAIR_PROMPT = PromptTemplate.from_template("""This MySQL query failed.

Database schema:
{schema}

Question: {question}
Query: {sql}
Error: {error}

Write the corrected MySQL SELECT query. Output ONLY the SQL query.
SQLQuery:""")

EXPLAIN_PROMPT = PromptTemplate.from_template("""Explain in plain English what this MySQL query does.
Use at most 4 short bullet points. Do not repeat the SQL.

{sql}

Explanation:""")


def clean_sql(text: str) -> str:
    """Strip the markdown and chatter that small models tend to add."""
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", text, re.IGNORECASE | re.DOTALL)
    if fenced:
        text = fenced.group(1)
    text = re.sub(r"^\s*SQL\s*(Query)?\s*:", "", text.strip(), flags=re.IGNORECASE).strip()
    # Leave write statements intact so the guard rejects them by name
    if not re.match(r"(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT)\b", text, re.IGNORECASE):
        start = re.search(r"(?m)(^\s*\(?\s*|:\s*)(SELECT|WITH)\b", text, re.IGNORECASE)
        if start:
            text = text[start.start(2):] if start.group(1).startswith(":") else text[start.start():]
    # Keep the first statement; ignore semicolons inside quotes
    end = re.match(r"""(?:'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`[^`]*`|[^;'"`])*""", text)
    text = text[:end.end()] if end and text[end.end():].startswith(";") else text
    return re.split(r"\n\s*\n(?=(?:This|Explanation|Note)\b)", text)[0].strip()


def generate_sql(llm, question: str, previous=None) -> str:
    history = ""
    if previous:
        history = (
            "\nThe previous question was: {question}\nIts query was: {sql}\n"
            "If the new question is a follow-up, build on that query.\n"
        ).format(**previous)
    prompt = SQL_PROMPT.format(schema=schema_as_text(), history=history, question=question)
    return clean_sql(llm.invoke(prompt))


def repair_sql(llm, question: str, sql: str, error: str) -> str:
    prompt = REPAIR_PROMPT.format(schema=schema_as_text(), question=question, sql=sql, error=error)
    return clean_sql(llm.invoke(prompt))


def explain_sql(llm, sql: str) -> str:
    return llm.invoke(EXPLAIN_PROMPT.format(sql=sql)).strip()
