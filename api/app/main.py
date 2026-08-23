from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import require_user
from app.config import settings, verify_prod_config
from app.routers import (
    accounts, attachments, auth, boards, cards, categories, checklists, debts, goals, imports,
    investments, labels, merchant_rules, metrics, moves, notes, obligations, pockets, series,
    stats, summary, transactions, visits,
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Fail-fast: в проде (COOKIE_SECURE=true) не даём стартовать с дефолтным
    # SESSION_SECRET/пустым APP_PASSWORD_HASH — иначе подделка cookie = доступ
    # без логина. НЕ на уровне импорта модуля: тесты идут через
    # httpx.ASGITransport и lifespan не запускают, поэтому их не затрагивает.
    verify_prod_config(settings)
    yield


app = FastAPI(
    title="Forge Finance API",
    lifespan=lifespan,
    # В проде (cookie_secure=true) отключаем публичные Swagger/ReDoc/OpenAPI —
    # не палим схему API наружу. В dev остаются дефолтные пути.
    docs_url=None if settings.cookie_secure else "/docs",
    redoc_url=None if settings.cookie_secure else "/redoc",
    openapi_url=None if settings.cookie_secure else "/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(accounts.router, dependencies=[Depends(require_user)])
app.include_router(attachments.router, dependencies=[Depends(require_user)])
app.include_router(auth.router)
app.include_router(boards.router, dependencies=[Depends(require_user)])
app.include_router(cards.router, dependencies=[Depends(require_user)])
app.include_router(checklists.router, dependencies=[Depends(require_user)])
app.include_router(categories.router, dependencies=[Depends(require_user)])
app.include_router(debts.router, dependencies=[Depends(require_user)])
app.include_router(goals.router, dependencies=[Depends(require_user)])
app.include_router(imports.router, dependencies=[Depends(require_user)])
app.include_router(investments.router, dependencies=[Depends(require_user)])
app.include_router(labels.router, dependencies=[Depends(require_user)])
app.include_router(merchant_rules.router, dependencies=[Depends(require_user)])
app.include_router(metrics.router, dependencies=[Depends(require_user)])
app.include_router(moves.router, dependencies=[Depends(require_user)])
app.include_router(notes.router, dependencies=[Depends(require_user)])
app.include_router(obligations.router, dependencies=[Depends(require_user)])
app.include_router(pockets.router, dependencies=[Depends(require_user)])
app.include_router(series.router, dependencies=[Depends(require_user)])
app.include_router(stats.router, dependencies=[Depends(require_user)])
app.include_router(summary.router, dependencies=[Depends(require_user)])
app.include_router(transactions.router, dependencies=[Depends(require_user)])
app.include_router(visits.router, dependencies=[Depends(require_user)])


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
