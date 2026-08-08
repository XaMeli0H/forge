from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import require_user
from app.config import settings
from app.routers import (
    accounts, auth, categories, debts, imports, investments, pockets, series, summary, transactions,
)

app = FastAPI(title="Forge Finance API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(accounts.router, dependencies=[Depends(require_user)])
app.include_router(auth.router)
app.include_router(categories.router, dependencies=[Depends(require_user)])
app.include_router(debts.router, dependencies=[Depends(require_user)])
app.include_router(imports.router, dependencies=[Depends(require_user)])
app.include_router(investments.router, dependencies=[Depends(require_user)])
app.include_router(pockets.router, dependencies=[Depends(require_user)])
app.include_router(series.router, dependencies=[Depends(require_user)])
app.include_router(summary.router, dependencies=[Depends(require_user)])
app.include_router(transactions.router, dependencies=[Depends(require_user)])


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
