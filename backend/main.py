import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from backend.database import init_db
from backend.routers import games, picks, dashboard, teams, auth, tick, admin, kalshi, leaderboard, avatars, export, records, model_stats, insights, talk, live, stats, news

app = FastAPI(title="NFL Betting Tracker API")

_extra_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:41827", *_extra_origins],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(games.router)
app.include_router(picks.router)
app.include_router(dashboard.router)
app.include_router(teams.router)
app.include_router(tick.router)
app.include_router(admin.router)
app.include_router(kalshi.router)
app.include_router(leaderboard.router)
app.include_router(avatars.router)
app.include_router(export.router)
app.include_router(records.router)
app.include_router(model_stats.router)
app.include_router(insights.router)
app.include_router(talk.router)
app.include_router(live.router)
app.include_router(stats.router)
app.include_router(news.router)


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/api/health")
def health():
    return {"status": "ok"}
