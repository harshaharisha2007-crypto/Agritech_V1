"""AgriTech FastAPI entrypoint."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import init_db
from app.routers import crops, disease, market, marketplace, news, soil, weather


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


settings = get_settings()

app = FastAPI(
    title="AgriTech API",
    description="Portable Smart Farming Backend (AI Leaf Diagnostics, Mandi Prices, Weather, Marketplace & Soil Cards)",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(crops.router)
app.include_router(disease.router)
app.include_router(market.router)
app.include_router(weather.router)
app.include_router(marketplace.router)
app.include_router(news.router)
app.include_router(soil.router)


@app.get("/")
def root():
    return {
        "service": "AgriTech API",
        "status": "running",
        "ai_mode": settings.ai_mode,
        "docs": "/docs",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "ai_mode": settings.ai_mode,
        "db_dialect": settings.normalized_database_url.split(":", 1)[0],
    }
