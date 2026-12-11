import os
from datetime import datetime, timezone

import requests

ROLLER_CLIENT_ID     = os.environ["ROLLER_CLIENT_ID"]
ROLLER_CLIENT_SECRET = os.environ["ROLLER_CLIENT_SECRET"]

_token_cache = {"token": None, "expires_at": 0}


def get_token():
    now = datetime.now(timezone.utc).timestamp()
    if _token_cache["token"] and now < _token_cache["expires_at"] - 60:
        return _token_cache["token"]
    resp = requests.post(
        "https://api.roller.app/token",
        json={
            "grant_type": "client_credentials",
            "client_id": ROLLER_CLIENT_ID,
            "client_secret": ROLLER_CLIENT_SECRET,
        },
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    _token_cache["token"] = data["access_token"]
    _token_cache["expires_at"] = now + data.get("expires_in", 86400)
    return _token_cache["token"]


def venue_today():
    """Today's date in the venue's timezone (VENUE_TIMEZONE, default UTC).
    Roller interprets API dates in the venue's timezone."""
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo(os.environ.get("VENUE_TIMEZONE") or "UTC")).date()
