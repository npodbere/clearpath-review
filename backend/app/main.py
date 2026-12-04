from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import check_production_settings, get_settings
from app.db import get_session
from app.errors import register_error_handlers
from app.routes import session as session_routes
from app.routes import affiliates as affiliate_routes
from app.routes import insights as insight_routes
from app.routes import review as review_routes
from app.routes import submissions as submission_routes

# Refuse to start with insecure production settings (e.g. the development JWT secret).
check_production_settings(get_settings())

app = FastAPI(title="ClearPath Review API", version="0.1.0")
register_error_handlers(app)
app.include_router(session_routes.router)
app.include_router(submission_routes.router)
app.include_router(review_routes.router)
app.include_router(affiliate_routes.router)
app.include_router(insight_routes.router)


@app.get("/api/health")
def health(session: Session = Depends(get_session)) -> dict:
    """Liveness plus a real database round trip, so a deploy proves the DB is wired up."""
    try:
        db_version = session.execute(text("select version()")).scalar_one()
        db = {"ok": True, "version": db_version.split(",")[0]}
    except Exception as exc:  # report, don't crash: health must always answer
        db = {"ok": False, "error": exc.__class__.__name__}
    return {"api": "ok", "db": db}


def mount_frontend(app: FastAPI, dist: Path) -> None:
    """Serve the built React app from the same service (one URL in production)."""
    dist = dist.resolve()
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        # An unknown API path is an error, not a page: answering it with index.html would turn
        # a typo in an API call into a confusing 200.
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        # Real files (favicon etc.) are served as-is; every other route goes to the React app.
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(dist):
            return FileResponse(candidate)
        return FileResponse(dist / "index.html")


_dist = Path(get_settings().frontend_dist)
if _dist.is_dir():
    mount_frontend(app, _dist)
