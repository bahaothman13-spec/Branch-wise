"""Run project checks. Optional database probe performs SELECT 1 only."""
import argparse
import ast
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent


def run(command):
    subprocess.run(command, cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", action="store_true")
    args = parser.parse_args()
    sources = list((ROOT / "backend").rglob("*.py"))
    for path in sources:
        ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    print(f"Python syntax: {len(sources)} files passed", flush=True)
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js is required for JavaScript syntax checks.")
    scripts = sorted((ROOT / "frontend/assets/js").rglob("*.js"))
    for script in scripts:
        run([node, "--check", str(script)])
    print(f"JavaScript syntax: {len(scripts)} files passed", flush=True)
    run([sys.executable, "-m", "pip", "check"])
    run([sys.executable, "-m", "pytest", "-q"])
    if args.database:
        sys.path.insert(0, str(ROOT / "backend"))
        from src.application import create_app
        from src.config.database import db
        from sqlalchemy import text
        try:
            app = create_app()
            with app.app_context(), db.engine.connect() as connection:
                assert connection.execute(text("SELECT 1")).scalar_one() == 1
        except Exception as error:
            print(f"Database check failed: {type(error).__name__}. Check local backend/.env.")
            return 1
        print("MySQL read-only connection passed.")
    print("Source checks passed. Production blockers are documented in docs/READINESS.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
