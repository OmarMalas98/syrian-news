from contextlib import asynccontextmanager
from hmac import compare_digest
from pathlib import Path
import os

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from database import add_source, connect, list_sources, load_events, migrate, read_snapshot
from publisher_http import canonical_url

PUBLIC = Path(__file__).with_name("public")
basic = HTTPBasic(auto_error=False, realm="Syrian News Admin")


def require_admin(credentials: HTTPBasicCredentials | None = Depends(basic)):
    password = os.environ.get("NEWS_ADMIN_PASSWORD")
    if not password:
        raise HTTPException(503, "Admin access is not configured")
    valid = credentials is not None and compare_digest(credentials.password.encode(), password.encode())
    if not valid or credentials.username != "admin":
        raise HTTPException(401, "Admin login required",
                            headers={"WWW-Authenticate": 'Basic realm="Syrian News Admin"'})


class SourceInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=1, max_length=2000)


@asynccontextmanager
async def lifespan(app):
    migrate()
    yield


app = FastAPI(title="كيف نقلوها؟", lifespan=lifespan)


@app.get("/api/health")
def health():
    with connect() as db:
        db.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/api/events")
def events(q: str = Query(default="", max_length=100),
           limit: int = Query(default=12, ge=1, le=40),
           offset: int = Query(default=0, ge=0)):
    with connect() as db:
        result = read_snapshot(db)
        items = load_events(db, limit=limit + 1, offset=offset, query=q.strip())
    return {**result, "events": items[:limit], "next_offset": offset + limit if len(items) > limit else None}


@app.get("/api/events/{event_id}")
def event(event_id: int):
    with connect() as db:
        items = load_events(db, event_id=event_id, limit=1)
    if not items:
        raise HTTPException(404, "Comparison not found")
    return items[0]


@app.get("/admin", dependencies=[Depends(require_admin)], include_in_schema=False)
def admin_dashboard():
    return FileResponse(PUBLIC.parent / "admin.html", headers={"Cache-Control": "no-store"})


@app.get("/api/admin/sources", dependencies=[Depends(require_admin)])
def admin_sources(response: Response):
    response.headers["Cache-Control"] = "no-store"
    with connect() as db:
        return {"sources": list_sources(db)}


@app.post("/api/admin/sources", dependencies=[Depends(require_admin)], status_code=201)
def create_source(source: SourceInput, response: Response):
    response.headers["Cache-Control"] = "no-store"
    name = " ".join(source.name.split())
    if not name:
        raise HTTPException(422, "أدخل اسم الناشر.")
    try:
        url = canonical_url(source.url)
    except ValueError as exc:
        raise HTTPException(422, "أدخل رابط HTTPS عاماً لخلاصة RSS.") from exc
    try:
        with connect() as db:
            return {"id": add_source(db, name, url), "name": name, "url": url}
    except ValueError as exc:
        raise HTTPException(409, "هذه الخلاصة مسجّلة بالفعل.") from exc


app.mount("/", StaticFiles(directory=PUBLIC, html=True), name="ui")
