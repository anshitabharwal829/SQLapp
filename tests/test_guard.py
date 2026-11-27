import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from chain import clean_sql
from guard import UnsafeSQLError, validate


def check(sql):
    return validate(sql, "practice_db", 100)


class GuardTests(unittest.TestCase):
    def test_allows_reads(self):
        for sql in [
            "SELECT * FROM Employees",
            "SELECT * FROM practice_db.Employees LIMIT 5;",
            "SELECT name FROM Employees WHERE name LIKE 'A%'",
            "WITH t AS (SELECT * FROM Employees) SELECT COUNT(*) FROM t",
            "SELECT name FROM Employees UNION SELECT department FROM Employees",
        ]:
            check(sql)

    def test_blocks_unsafe(self):
        for sql in [
            "DROP TABLE Employees",
            "DELETE FROM Employees",
            "UPDATE Employees SET salary = 0",
            "SELECT 1; DROP TABLE Employees",
            "SELECT * FROM mysql.user",
            "SELECT * FROM information_schema.tables",
            "SELECT * FROM Employees INTO OUTFILE '/tmp/x'",
            "SELECT * FROM Employees FOR UPDATE",
            "SELECT LOAD_FILE('/etc/passwd')",
            "SELECT SLEEP(10)",
            "SELECT mysql.some_function()",
            "SELECT * FROM Employees WHERE emp_id IN (SELECT 1 FROM mysql.user)",
            "SHOW TABLES",
            "SET GLOBAL max_connections = 1",
        ]:
            with self.subTest(sql=sql), self.assertRaises(UnsafeSQLError):
                check(sql)

    def test_strips_executable_comments(self):
        self.assertNotIn("SLEEP", check("SELECT 1 /*! , SLEEP(5) */").upper())

    def test_caps_rows(self):
        self.assertIn("LIMIT 101", check("SELECT * FROM Employees"))
        self.assertIn("LIMIT 101", check("SELECT * FROM Employees LIMIT 100000"))
        self.assertIn("LIMIT 5", check("SELECT * FROM Employees LIMIT 5"))


class CleanSqlTests(unittest.TestCase):
    def test_cleans_model_output(self):
        self.assertEqual(clean_sql("```sql\nSELECT 1;\n```"), "SELECT 1")
        self.assertEqual(clean_sql("SQLQuery: SELECT 1; SELECT 2"), "SELECT 1")
        self.assertEqual(clean_sql("Here is the query:\nSELECT 1"), "SELECT 1")
        self.assertEqual(clean_sql("SELECT ';' AS a;"), "SELECT ';' AS a")


if __name__ == "__main__":
    unittest.main()
