#!/usr/bin/env python3

import json
import os
import urllib.parse
import urllib.request

from common import DATA_DIR, get_jellyfin_config
from datetime import datetime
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


def api_get(url: str):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    print(f"Fetching {ITEM_TYPES} from {JELLYFIN_URL}...")
    params = urllib.parse.urlencode({
        "Recursive": "true",
        "IncludeItemTypes": ITEM_TYPES,
        "Fields": FIELDS,
        "EnableImageTypes": "Primary,Backdrop,Logo,Banner,Thumb,Art,Disc",
        "ImageTypeLimit": "1",
    })
    items = api_get(f"{JELLYFIN_URL}/Items?{params}").get("Items", [])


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
        "fetched_at": datetime.now().isoformat(timespec="seconds"),
        "server": JELLYFIN_URL,
        "total_items": len(items),
        "items": items,
    }
    OUTPUT_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(items)} items to {OUTPUT_FILE.resolve()}")


if __name__ == "__main__":
    main()
