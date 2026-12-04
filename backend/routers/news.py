from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.auth import get_current_user
from backend.bluesky_news import get_ticker_news
from backend.database import db_session
from backend.push import (
    delete_subscription,
    get_user_push_status,
    is_push_configured,
    save_subscription,
    send_push_notification,
    vapid_public_key,
)

router = APIRouter(prefix="/api/news", tags=["news"])


class PushKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubscribeBody(BaseModel):
    endpoint: str
    keys: PushKeys
    sports: Optional[str] = "all"


class PushUnsubscribeBody(BaseModel):
    endpoint: str


@router.get("/ticker")
def news_ticker(sport: str = "all", limit: int = 20, _user: dict = Depends(get_current_user)):
    return get_ticker_news(sport=sport, limit=limit)


@router.get("/push/vapid-key")
def push_vapid_key(_user: dict = Depends(get_current_user)):
    return {"public_key": vapid_public_key(), "configured": is_push_configured()}


@router.get("/push/status")
def push_status(user: dict = Depends(get_current_user)):
    with db_session() as conn:
        return get_user_push_status(conn, user["user_id"])


@router.post("/push/subscribe")
def push_subscribe(body: PushSubscribeBody, user: dict = Depends(get_current_user)):
    if not is_push_configured():
        raise HTTPException(status_code=503, detail="Push notifications are not configured on the server.")
    with db_session() as conn:
        save_subscription(
            conn,
            user_id=user["user_id"],
            endpoint=body.endpoint,
            p256dh=body.keys.p256dh,
            auth=body.keys.auth,
            sports=body.sports or "all",
        )
        return get_user_push_status(conn, user["user_id"])


@router.post("/push/unsubscribe")
def push_unsubscribe(body: PushUnsubscribeBody, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        delete_subscription(conn, user["user_id"], body.endpoint)
        return get_user_push_status(conn, user["user_id"])


@router.post("/push/test")
def push_test(user: dict = Depends(get_current_user)):
    if not is_push_configured():
        raise HTTPException(status_code=503, detail="Push notifications are not configured on the server.")
    with db_session() as conn:
        subs = conn.execute(
            "SELECT endpoint, p256dh, auth FROM push_subscriptions WHERE user_id = ?",
            (user["user_id"],),
        ).fetchall()
        if not subs:
            raise HTTPException(status_code=400, detail="No active push subscription for this account.")
        sent = sum(
            1
            for sub in subs
            if send_push_notification(
                conn,
                sub,
                title="Pick Six Alerts Active",
                body="You'll receive breaking NFL & NBA news alerts right here.",
                url="/",
                tag="picksix-test",
            )
        )
    return {"sent": sent}
