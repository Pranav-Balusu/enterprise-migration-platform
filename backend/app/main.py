
from fastapi import FastAPI

app = FastAPI(
    title="Enterprise Migration Platform",
    description=(
        "A framework for ERP-to-ODW migration "
        "and QlikView-to-Power BI conversion."
    ),
    version="0.1.0",
)


@app.get("/")
def root():
    return {
        "message": "Enterprise Migration Platform API",
        "status": "running",
        "version": "0.1.0",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "enterprise-migration-platform",
    }
