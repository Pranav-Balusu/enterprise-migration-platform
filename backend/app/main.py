"""Application entry point."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.assist import router as assist_router
from .api.documents import router as documents_router
from .api.studio import router as studio_router

WEB = Path(__file__).parent / "web"

app = FastAPI(
    title="Enterprise Migration Platform",
    description="A framework for ERP-to-ODW migration and QlikView-to-Power BI conversion.",
    version="0.1.0",
)
app.include_router(assist_router)
app.include_router(documents_router)
app.include_router(studio_router)
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith(("/dashboard", "/studio", "/assist", "/static")):
        response.headers["Content-Security-Policy"] = "default-src 'self'"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def root():
    return {"message": "Enterprise Migration Platform API", "status": "running", "version": "0.1.0"}


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "enterprise-migration-platform"}


@app.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(WEB / "index.html")


@app.get("/studio", include_in_schema=False)
def studio():
    return FileResponse(WEB / "studio.html")


@app.get("/assist", include_in_schema=False)
def assist_page():
    return FileResponse(WEB / "assist.html")
