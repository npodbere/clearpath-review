from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session

app = FastAPI(title="ClearPath Review API", version="0.1.0")


@app.get("/api/health")
def health(session: Session = Depends(get_session)) -> dict:
    """Liveness plus a real database round trip, so a deploy proves the DB is wired up."""
    try:
        db_version = session.execute(text("select version()")).scalar_one()
        db = {"ok": True, "version": db_version.split(",")[0]}
    except Exception as exc:  # report, don't crash: health must always answer
        db = {"ok": False, "error": exc.__class__.__name__}
    return {"api": "ok", "db": db}


# Serve the built React app from the same service (one URL in production).
_dist = Path(get_settings().frontend_dist).resolve()
if _dist.is_dir():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        # Real files (favicon etc.) are served as-is; every other route goes to the React app.
        candidate = (_dist / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(_dist):
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html")
