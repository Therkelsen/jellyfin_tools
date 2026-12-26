#!/usr/bin/env python3

import json
import os
import requests

from common import DATA_DIR, get_jellyfin_config
from datetime import datetime, timezone
from pathlib import Path

JELLYFIN_URL, API_KEY, HEADERS = get_jellyfin_config()
OUTPUT_FILE = Path(os.environ.get("OUTPUT_FILE", DATA_DIR / "jellyfin_dump.json"))

ITEM_TYPES = "Movie,Series"
FIELDS = ",".join([
    "Overview", "Genres", "People", "ProviderIds",
    "OfficialRating", "CommunityRating", "CriticRating",
    "PremiereDate", "ProductionYear", "Path", "Taglines",
    "Studios", "Tags", "MediaSources", "DateCreated",
    "ImageTags", "BackdropImageTags",
])


def api_get(url: str, params: dict | None = None):
    r = requests.get(url, headers=HEADERS, params=params, timeout=60)
    r.raise_for_status()
    return r.json()


def main():
    print(f"Fetching {ITEM_TYPES} from {JELLYFIN_URL}...")
    params = {
        "Recursive": "true",
        "IncludeItemTypes": ITEM_TYPES,
        "Fields": FIELDS,
        "EnableImageTypes": "Primary,Backdrop,Logo,Banner,Thumb,Art,Disc",
        "ImageTypeLimit": "1",
    }
    items = api_get(f"{JELLYFIN_URL}/Items", params=params).get("Items", [])

    print(f"Fetching image dimensions for {len(items)} items...")
    for idx, item in enumerate(items, 1):
        try:
            images = api_get(f"{JELLYFIN_URL}/Items/{item['Id']}/Images")
            item["ImageInfo"] = [
                {
                    "ImageType": img.get("ImageType"),
                    "Width": img.get("Width"),
                    "Height": img.get("Height"),
                    "ImageIndex": img.get("ImageIndex", 0),
                }
                for img in images
            ]
        except Exception as e:
            item["ImageInfo"] = []
            print(f"  [warn] {item.get('Name')}: {e}")
        if idx % 50 == 0 or idx == len(items):
            print(f"  {idx}/{len(items)}")

    payload = {
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "server": JELLYFIN_URL,
        "total_items": len(items),
        "items": items,
    }
    OUTPUT_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(items)} items to {OUTPUT_FILE.resolve()}")


if __name__ == "__main__":
    main()
