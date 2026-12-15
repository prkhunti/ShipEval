from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.config import settings
from apps.api.models import dataset as _dataset_models  # noqa: F401 — registers ORM models
from apps.api.models import run as _run_models  # noqa: F401 — registers ORM models
from apps.api.models import system as _system_models  # noqa: F401 — registers ORM models
from apps.api.routers import datasets, failures, models, runs, systems

app = FastAPI(
    title=settings.app_title,
    version=settings.app_version,
    debug=settings.debug,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(systems.router)
app.include_router(datasets.router)
app.include_router(models.router)
app.include_router(runs.router)
app.include_router(failures.router)


@app.get("/health", tags=["Health"])
def health() -> dict:
    return {"status": "ok", "version": settings.app_version}
