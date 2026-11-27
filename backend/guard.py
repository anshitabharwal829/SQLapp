# Read-only SQL validation

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

BLOCKED_FUNCTIONS = {
    "load_file", "sleep", "benchmark", "get_lock", "release_lock",
    "release_all_locks", "sys_exec", "sys_eval", "master_pos_wait",
}
BLOCKED_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter,
    exp.Command, exp.Into, exp.Lock, exp.Set,
)


class UnsafeSQLError(ValueError):
    pass


def validate(sql: str, db_name: str, max_rows: int) -> str:
    """Return SQL that is safe to execute, or raise UnsafeSQLError.

    The returned text is regenerated from the parse tree without comments, so
    MySQL only ever sees what was checked here (/*! ... */ comments would
    otherwise be executed by the server).
    """
    try:
        statements = [
            s for s in sqlglot.parse(sql, read="mysql")
            if s is not None and not isinstance(s, exp.Semicolon)
        ]
    except SqlglotError as e:
        raise UnsafeSQLError(f"Could not parse SQL: {str(e).splitlines()[0]}")

    if len(statements) != 1:
        raise UnsafeSQLError("Exactly one SQL statement is allowed.")
    tree = statements[0]
    if not isinstance(tree, exp.Query):
        raise UnsafeSQLError("Only SELECT queries are allowed.")

    for node in tree.walk():
        if isinstance(node, BLOCKED_NODES):
            raise UnsafeSQLError(f"{type(node).__name__.upper()} is not allowed.")
        if isinstance(node, exp.Func):
            name = node.name if isinstance(node, exp.Anonymous) else node.sql_name()
            if name.lower() in BLOCKED_FUNCTIONS:
                raise UnsafeSQLError(f"Function {name.upper()} is not allowed.")
        if isinstance(node, exp.Dot) and isinstance(node.expression, exp.Func):
            raise UnsafeSQLError("Schema-qualified functions are not allowed.")
        if isinstance(node, exp.Table):
            if node.catalog or (node.db and node.db.lower() != db_name.lower()):
                raise UnsafeSQLError(f"Only the '{db_name}' database can be queried.")

    # Cap the result size (one extra row tells us the result was truncated)
    limit = tree.args.get("limit")
    value = limit.expression if limit else None
    if not (isinstance(value, exp.Literal) and value.is_int and int(value.this) <= max_rows):
        tree = tree.limit(max_rows + 1)

    return tree.sql(dialect="mysql", comments=False, pretty=True)
