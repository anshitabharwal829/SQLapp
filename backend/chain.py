# Core logic

from langchain_experimental.sql import SQLDatabaseChain
from langchain_core.prompts import PromptTemplate
from llm import get_llm
from db import get_db

def get_chain():
    llm = get_llm()
    db = get_db()

    template = """
You are an expert MySQL assistant. Convert natural language questions into valid MySQL queries.

CRITICAL: Output ONLY the SQL query. No explanations, no markdown, no multiple queries.

Rules:
- Only generate SELECT SQL queries
- Never use DELETE, UPDATE, DROP, or INSERT
- Never use ROW_NUMBER(), RANK(), or any window functions
- Always add LIMIT 10 at the end unless the question asks for aggregation (COUNT, AVG, SUM)
- Use correct table and column names from the table info below
- For "last 6 months": WHERE join_date >= DATE_SUB(CURDATE(), INTERVAL 6 MONTH)
- For "above average salary": WHERE salary > (SELECT AVG(salary) FROM Employees)
- For "top N per department": use a correlated subquery like:
  SELECT department, name, salary FROM Employees e1
  WHERE (SELECT COUNT(*) FROM Employees e2 WHERE e2.department = e1.department AND e2.salary > e1.salary) < N
  ORDER BY department, salary DESC LIMIT 10

Table info:
{table_info}

Question: {input}
SQLQuery:"""

    prompt = PromptTemplate(
        input_variables=["table_info", "input"],
        template=template
    )

    return SQLDatabaseChain.from_llm(
        llm=llm,
        db=db,
        prompt=prompt,
        verbose=True,
        return_intermediate_steps=True
    )
