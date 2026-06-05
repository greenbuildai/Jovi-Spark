#!/usr/bin/env python
"""Spark entrypoint.

    python run.py            # init db, (first-run) seed demo data, serve UI+API
    python run.py --seed     # force re-seed demo data
    python run.py --no-seed  # skip demo seeding
    python run.py --reset    # wipe the local DB and start fresh

Open http://127.0.0.1:8000 once it's running.
"""
from __future__ import annotations

import sys

# Windows consoles default to cp1252 and choke on the UI's unicode glyphs.
# Force UTF-8 so startup banners / logs never crash the process.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass


def _preflight() -> None:
    missing = []
    for mod in ("fastapi", "uvicorn", "httpx", "pydantic"):
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        print("\n[Spark] Missing core dependencies: " + ", ".join(missing))
        print("        Install them with:  pip install -r requirements.txt\n")
        sys.exit(1)


def main() -> None:
    _preflight()

    args = set(sys.argv[1:])

    from spark.config import settings
    from spark.database import init_db
    from spark.database.db import get_connection

    if "--reset" in args:
        try:
            settings.db_path.unlink(missing_ok=True)
            print(f"[Spark] Removed {settings.db_path}")
        except Exception as e:  # pragma: no cover
            print(f"[Spark] Could not remove DB: {e}")

    init_db()

    # Seed on first run (empty DB) unless suppressed, or force with --seed.
    from spark.seed import seed_demo, is_empty

    if "--seed" in args or ("--no-seed" not in args and is_empty()):
        n = seed_demo()
        if n:
            print(f"[Spark] Seeded demo data ({n} records). Use --no-seed to skip next time.")

    caps_line()
    print(f"\n[Spark] Serving on http://{settings.host}:{settings.port}  (Ctrl+C to stop)\n")

    import uvicorn

    uvicorn.run(
        "spark.api.app:app",
        host=settings.host,
        port=settings.port,
        reload=settings.env.lower() == "development" and "--reload" in args,
        log_level="info",
    )


def caps_line() -> None:
    from spark.config import detect_capabilities

    caps = detect_capabilities()
    live = [k for k, v in caps.as_dict().items() if v]
    sample = [k for k, v in caps.as_dict().items() if not v]
    print("\n[Spark] Integration status")
    print("        LIVE   :", ", ".join(live) if live else "(none — add keys in .env)")
    print("        SAMPLE :", ", ".join(sample) if sample else "(none)")
    if not caps.llm:
        print("        Note   : No OPENAI_API_KEY — briefings use the offline synthesiser.")


if __name__ == "__main__":
    main()
