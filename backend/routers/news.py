from fastapi import APIRouter, Depends

from backend.auth import get_current_user
from backend.bluesky_news import get_ticker_news

router = APIRouter(prefix="/api/news", tags=["news"])


@router.get("/ticker")
def news_ticker(sport: str = "all", limit: int = 20, _user: dict = Depends(get_current_user)):
    return get_ticker_news(sport=sport, limit=limit)
