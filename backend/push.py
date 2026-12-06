"""Web Push (VAPID) subscription management and breaking-news alert dispatch."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone

from pywebpush import WebPushException, webpush

from backend.bluesky_news import get_ticker_news
from backend.database import db_session

VALID_SPORTS = ("all", "nfl", "nba", "soccer")
ALERT_LOOKBACK_HOURS = 2

_BREAKING_RE = re.compile(
    r"\b("
    r"breaking|status alert|ruled out|out for|placed on ir|injured reserve|"
    r"questionable|doubtful|inactive|active|starting|benched|suspended|"
    r"traded|trade|signing|signed|waived|claimed|released|fired|hired|"
    r"surgery|torn|concussion|fracture|expected to miss|season-ending|"
    r"schefter|rapoport|pelissero|shams|stein"
    r")\b",
    re.IGNORECASE,
)


def vapid_public_key() -> str:
    return os.environ.get("VAPID_PUBLIC_KEY", "").strip()


def vapid_private_key() -> str:
    return os.environ.get("VAPID_PRIVATE_KEY", "").strip()


def vapid_subject() -> str:
    return os.environ.get("VAPID_CLAIMS_SUB", "mailto:alerts@picksix.app").strip()


def is_push_configured() -> bool:
    return bool(vapid_public_key() and vapid_private_key())


def normalize_push_sports(value: str | None) -> str:
    return value if value in VALID_SPORTS else "all"


def save_subscription(conn, user_id: int, endpoint: str, p256dh: str, auth: str, sports: str = "all") -> None:
    now = datetime.now(timezone.utc).isoformat()
    norm_sports = normalize_push_sports(sports)
    conn.execute(
        """INSERT INTO push_subscriptions (user_id, endpoint, p256dh, auth, sports, created_at)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(endpoint) DO UPDATE SET
               user_id = excluded.user_id,
               p256dh = excluded.p256dh,
               auth = excluded.auth,
               sports = excluded.sports""",
        (user_id, endpoint, p256dh, auth, norm_sports, now),
    )


def delete_subscription(conn, user_id: int, endpoint: str) -> None:
    conn.execute(
        "DELETE FROM push_subscriptions WHERE user_id = ? AND endpoint = ?",
        (user_id, endpoint),
    )


def get_user_push_status(conn, user_id: int) -> dict:
    rows = conn.execute(
        "SELECT endpoint, sports FROM push_subscriptions WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    return {
        "configured": is_push_configured(),
        "subscribed": len(rows) > 0,
        "subscription_count": len(rows),
        "sports": rows[0]["sports"] if rows else "all",
    }


def send_push_notification(conn, sub_row, title: str, body: str, url: str = "/", tag: str = "picksix-news") -> bool:
    priv = vapid_private_key()
    if not priv:
        return False
    subscription_info = {
        "endpoint": sub_row["endpoint"],
        "keys": {"p256dh": sub_row["p256dh"], "auth": sub_row["auth"]},
    }
    payload = json.dumps({"title": title, "body": body, "url": url, "tag": tag})
    try:
        webpush(
            subscription_info=subscription_info,
            data=payload,
            vapid_private_key=priv,
            vapid_claims={"sub": vapid_subject()},
            ttl=3600,
        )
        return True
    except WebPushException as exc:
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        if status_code in (404, 410):
            conn.execute("DELETE FROM push_subscriptions WHERE endpoint = ?", (sub_row["endpoint"],))
        else:
            print(f"WebPush failed ({status_code}): {exc}")
        return False
    except Exception as exc:
        print(f"WebPush error: {exc}")
        return False


def is_breaking_alert(text: str) -> bool:
    return bool(_BREAKING_RE.search(text or ""))


def dispatch_news_alerts() -> dict:
    """Poll Bluesky NFL/NBA feeds and push unseen breaking alerts to subscribers."""
    if not is_push_configured():
        print("VAPID keys not configured; skipping news push dispatch.")
        return {"sent": 0, "alerts": 0}

    feed = get_ticker_news(sport="all", limit=30)
    items = feed.get("items", [])
    if not items:
        return {"sent": 0, "alerts": 0}

    cutoff = datetime.now(timezone.utc) - timedelta(hours=ALERT_LOOKBACK_HOURS)
    sent_total = 0
    alert_count = 0

    with db_session() as conn:
        subs = conn.execute("SELECT id, user_id, endpoint, p256dh, auth, sports FROM push_subscriptions").fetchall()
        if not subs:
            return {"sent": 0, "alerts": 0}

        for item in reversed(items):
            post_id = item["id"]
            created_raw = item.get("created_at") or ""
            try:
                created_dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
            except ValueError:
                continue
            if created_dt < cutoff:
                continue
            if not is_breaking_alert(item.get("text", "")):
                continue

            already = conn.execute("SELECT 1 FROM push_sent_news WHERE post_id = ?", (post_id,)).fetchone()
            if already:
                continue

            sport = item["sport"]
            title = f"{sport.upper()} Breaking News"
            body = item["text"][:220]
            url = item.get("url") or "/"
            delivered = 0

            for sub in subs:
                if sub["sports"] not in ("all", sport):
                    continue
                if send_push_notification(conn, sub, title=title, body=body, url=url, tag=f"news-{post_id[-16:]}"):
                    delivered += 1

            conn.execute(
                "INSERT INTO push_sent_news (post_id, sport, sent_at) VALUES (?, ?, ?) ON CONFLICT(post_id) DO NOTHING",
                (post_id, sport, datetime.now(timezone.utc).isoformat()),
            )
            sent_total += delivered
            alert_count += 1

    return {"sent": sent_total, "alerts": alert_count}
