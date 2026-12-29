"""Read-only SQL/schema audit. Uses EXPLAIN; never imports or modifies data.

DATABASE_URL/DB_* and DB_SSL_CA are loaded from backend/.env or the environment.
SQL fragments requiring runtime assembly are reported separately, not certified.
"""
import argparse
import ast
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from src.config.database import get_database_uri, get_engine_options


def audit(engine):
    queries = {}
    for path in sorted((ROOT / "backend/src").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            sql = node.value.strip()
            if re.match(r"^(SELECT\b[\s\S]*\bFROM\b|INSERT\s+(?:IGNORE\s+)?INTO\b|UPDATE\s+\w+\s+SET\b|DELETE\s+FROM\b)", sql, re.I):
                queries.setdefault(sql, {"file": str(path.relative_to(ROOT)), "line": node.lineno})
    passed, fragments, issues = [], [], []
    with engine.connect() as connection:
        tables = connection.execute(text("""SELECT TABLE_NAME FROM information_schema.tables
            WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME""")).scalars().all()
        for sql, location in queries.items():
            query = text("EXPLAIN " + sql)
            parameters = {name: (1 if name.lower() in {"limit", "lim", "offset", "off", "per_page"} else None)
                          for name in query._bindparams}
            try:
                connection.execute(query, parameters).all()
                passed.append(location)
            except SQLAlchemyError as error:
                errno = getattr(error.orig, "errno", None)
                item = {**location, "code": errno, "message": getattr(error.orig, "msg", "SQL audit failed.")}
                if errno == 1064:
                    fragments.append(item)
                else:
                    issues.append(item)
    return {"tables": tables, "static_sql_passed": len(passed),
            "runtime_fragments": fragments, "issues": issues,
            "scope": "EXPLAIN of extracted SQL strings; dynamic SQL requires integration tests."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    uri = get_database_uri()
    engine = create_engine(uri, **get_engine_options(uri))
    try:
        report = audit(engine)
    except Exception as error:
        print(f"Database audit failed: {type(error).__name__}. Check backend/.env and the CA file.")
        raise SystemExit(1)
    finally:
        engine.dispose()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Tables: {len(report['tables'])}; SQL checked: {report['static_sql_passed']}; "
          f"runtime fragments: {len(report['runtime_fragments'])}; issues: {len(report['issues'])}")
    for issue in report["issues"]:
        print(f"{issue['file']}:{issue['line']} MySQL {issue['code']}: {issue['message']}")
    raise SystemExit(bool(report["issues"]))
