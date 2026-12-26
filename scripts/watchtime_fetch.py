#!/usr/bin/env python3

import json
import os
import requests

from common import DATA_DIR, get_jellyfin_config
from datetime import datetime, timezone
from pathlib import Path

JELLYFIN_URL, API_KEY, HEADERS = get_jellyfin_config()
OUTPUT_FILE = Path(os.environ.get("WATCHTIME_FILE", DATA_DIR / "watchtime_dump.json"))


def get_item_size(item: dict) -> int:
    sources = item.get("MediaSources") or []
    if sources:
        return sum(s.get("Size", 0) or 0 for s in sources)
    return item.get("Size", 0) or 0


def main():
    print(f"Connecting to Jellyfin at {JELLYFIN_URL}...")
    r = requests.get(f"{JELLYFIN_URL}/Users", headers=HEADERS)
    r.raise_for_status()
    users = r.json()
    print(f"Found {len(users)} users. Fetching Movies, Series & Episodes...")

    # Pick the first admin user for size counting (falls back to users[0])
    size_user_id = next(
        (u["Id"] for u in users if u.get("Policy", {}).get("IsAdministrator")),
        users[0]["Id"],
    )

    media = {}

    for user in users:
        uid = user["Id"]
        is_size_user = uid == size_user_id
        # Only request MediaSources for the size user to keep API calls faster
        fields = "DateCreated,UserData,MediaSources" if is_size_user else "UserData"
        resp = requests.get(
            f"{JELLYFIN_URL}/Users/{uid}/Items",
            headers=HEADERS,
            params={
                "Recursive": "true",
                "IncludeItemTypes": "Movie,Series,Episode",
                "Fields": fields,
            },
        )
        resp.raise_for_status()

        for item in resp.json().get("Items", []):
            item_id = item["Id"]
            item_type = item.get("Type")
            ud = item.get("UserData", {})
            play_count = ud.get("PlayCount", 0) or 0
            last_played = ud.get("LastPlayedDate")

            if item_type in ("Movie", "Series"):
                if item_id not in media:
                    media[item_id] = {
                        "id": item_id,
                        "name": item.get("Name", "Unknown"),
                        "type": item_type,
                        "total_plays": 0,
                        "last_played": None,
                        "size_bytes": get_item_size(item) if (is_size_user and item_type == "Movie") else 0,
                    }
                elif is_size_user and item_type == "Movie" and media[item_id]["size_bytes"] == 0:
                    media[item_id]["size_bytes"] = get_item_size(item)

                if item_type == "Movie":
                    media[item_id]["total_plays"] += play_count
                    if last_played and (
                        media[item_id]["last_played"] is None
                        or last_played > media[item_id]["last_played"]
                    ):
                        media[item_id]["last_played"] = last_played

            elif item_type == "Episode":
                sid = item.get("SeriesId")
                if not sid:
                    continue
                if sid not in media:
                    media[sid] = {
                        "id": sid,
                        "name": item.get("SeriesName", "Unknown"),
                        "type": "Series",
                        "total_plays": 0,
                        "last_played": None,
                        "size_bytes": 0,
                    }
                if is_size_user:
                    media[sid]["size_bytes"] += get_item_size(item)
                media[sid]["total_plays"] += play_count
                if last_played and (
                    media[sid]["last_played"] is None
                    or last_played > media[sid]["last_played"]
                ):
                    media[sid]["last_played"] = last_played

    payload = {
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "server": JELLYFIN_URL,
        "total_users": len(users),
        "total_items": len(media),
        "watch_stats": media,
    }
    OUTPUT_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(media)} items ({len(users)} users) to {OUTPUT_FILE.resolve()}")


if __name__ == "__main__":
    main()