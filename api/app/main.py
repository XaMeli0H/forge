from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
app.include_router(accounts.router)
app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(debts.router)
app.include_router(imports.router)
app.include_router(investments.router)
app.include_router(pockets.router)
app.include_router(series.router)
app.include_router(summary.router)
app.include_router(transactions.router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
